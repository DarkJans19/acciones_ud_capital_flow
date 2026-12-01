import hashlib
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import pytest
import sqlalchemy as sa

from acciones_ud.identity.adapters.outbound.persistence import tables as t
from acciones_ud.identity.adapters.outbound.security.tokens import TokenGenerator
from acciones_ud.identity.application.password import PasswordService
from acciones_ud.identity.composition import auth_uow, password_hasher
from acciones_ud.shared.domain.clock import SystemClock
from tests.identity.test_postgres_api import client, register_and_login

pytestmark = pytest.mark.db


class CapturingNotifier:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    async def send(self, email: str, link: str) -> None:
        self.sent.append((email, link))


def token_from(link: str) -> str:
    return parse_qs(urlparse(link).query)["token"][0]


def install(app: object, notifier: CapturingNotifier) -> None:
    settings = app.state.settings
    app.state.password_service = PasswordService(
        auth_uow,
        password_hasher(),
        TokenGenerator(),
        SystemClock(),
        notifier,
        settings.password_reset_ttl_minutes * 60,
        settings.frontend_url,
        settings.password_reset_path,
    )


async def test_password_reset_flow_changes_only_that_account(postgres_app: object) -> None:
    app = postgres_app
    notifier = CapturingNotifier()
    install(app, notifier)
    async with client(app) as http, client(app) as other:
        email = app.state.test_tag + "-reset@example.com"
        enrolled = await register_and_login(http, email)
        await register_and_login(other, app.state.test_tag + "-other@example.com")
        assert (await http.get("/api/v1/users/me")).status_code == 200

        missing = await http.post(
            "/api/v1/auth/password-reset",
            json={"email": app.state.test_tag + "-missing@example.com"},
        )
        assert missing.status_code == 202 and missing.json() == {"status": "accepted"}
        assert notifier.sent == []

        requested = await http.post(
            "/api/v1/auth/password-reset", json={"email": email.upper()}
        )
        assert requested.status_code == 202 and requested.json() == {"status": "accepted"}
        assert len(notifier.sent) == 1 and notifier.sent[0][0] == email
        token = token_from(notifier.sent[0][1])
        async with app.state.sql_factory() as session:
            stored = (
                await session.execute(
                    sa.select(t.password_reset_tokens.c.token_hash).where(
                        t.password_reset_tokens.c.user_id == UUID(enrolled["user"]["user_id"])
                    )
                )
            ).scalars().all()
        assert stored == [hashlib.sha256(token.encode()).digest()]

        confirmed = await http.post(
            "/api/v1/auth/password-reset/confirm",
            json={
                "token": token,
                "new_password": "FreshPassword123",
                "confirm_password": "FreshPassword123",
            },
        )
        assert confirmed.status_code == 204
        assert (await http.get("/api/v1/users/me")).status_code == 401
        assert (await other.get("/api/v1/users/me")).status_code == 200
        assert (
            await http.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "SafePassword123"},
            )
        ).status_code == 401
        assert (
            await http.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "FreshPassword123"},
            )
        ).status_code == 200
        replay = await http.post(
            "/api/v1/auth/password-reset/confirm",
            json={
                "token": token,
                "new_password": "AnotherPassword123",
                "confirm_password": "AnotherPassword123",
            },
        )
        assert replay.status_code == 400
        assert replay.json()["code"] == "PASSWORD_RESET_INVALID"


async def test_password_change_requires_current_password_and_closes_sessions(
    postgres_app: object,
) -> None:
    app = postgres_app
    notifier = CapturingNotifier()
    install(app, notifier)
    async with client(app) as http:
        email = app.state.test_tag + "-change@example.com"
        await register_and_login(http, email)

        wrong = await http.post(
            "/api/v1/users/me/password",
            json={
                "current_password": "WrongPassword123",
                "new_password": "FreshPassword123",
                "confirm_password": "FreshPassword123",
            },
        )
        assert wrong.status_code == 400
        assert wrong.json()["code"] == "INVALID_CURRENT_PASSWORD"
        assert (await http.get("/api/v1/users/me")).status_code == 200

        await http.post("/api/v1/auth/password-reset", json={"email": email})
        token = token_from(notifier.sent[-1][1])
        changed = await http.post(
            "/api/v1/users/me/password",
            json={
                "current_password": "SafePassword123",
                "new_password": "FreshPassword123",
                "confirm_password": "FreshPassword123",
            },
        )
        assert changed.status_code == 204
        assert (await http.get("/api/v1/users/me")).status_code == 401
        pending = await http.post(
            "/api/v1/auth/password-reset/confirm",
            json={
                "token": token,
                "new_password": "AnotherPassword123",
                "confirm_password": "AnotherPassword123",
            },
        )
        assert pending.status_code == 400
        assert (
            await http.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "SafePassword123"},
            )
        ).status_code == 401
        assert (
            await http.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "FreshPassword123"},
            )
        ).status_code == 200


async def test_password_reset_requests_are_throttled(postgres_app: object) -> None:
    app = postgres_app
    async with client(app) as http:
        email = app.state.test_tag + "-throttle@example.com"
        for _ in range(5):
            response = await http.post("/api/v1/auth/password-reset", json={"email": email})
            assert response.status_code == 202
        blocked = await http.post("/api/v1/auth/password-reset", json={"email": email})
        assert blocked.status_code == 429
        assert blocked.json()["code"] == "PASSWORD_RESET_THROTTLED"
