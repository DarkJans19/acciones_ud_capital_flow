from datetime import timedelta
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest
from pydantic import ValidationError

from acciones_ud.identity.adapters.inbound.http.schemas.password import (
    PasswordChangeIn,
    PasswordResetConfirmIn,
)
from acciones_ud.identity.adapters.outbound.security.passwords import PasswordHasher
from acciones_ud.identity.adapters.outbound.security.tokens import TokenGenerator
from acciones_ud.identity.application.password import PasswordService
from acciones_ud.identity.domain.auth_ports import Record
from acciones_ud.shared.domain.errors import AppError, ErrorCode
from tests.support.clock import FakeClock
from tests.support.identity_fakes import FakeAuthRepository, FakeAuthWorkFactory

TTL = 1800


class FakeNotifier:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.failure: Exception | None = None

    async def send(self, email: str, link: str) -> None:
        if self.failure is not None:
            raise self.failure
        self.sent.append((email, link))


@pytest.fixture
def password_setup() -> tuple[PasswordService, FakeAuthRepository, FakeClock, FakeNotifier]:
    hasher = PasswordHasher()
    user: Record = {
        "id": uuid4(),
        "email": "ana@example.com",
        "email_normalized": "ana@example.com",
        "password_hash": hasher.hash("Password123"),
        "account_status": "active",
        "totp_secret_enc": None,
        "totp_confirmed_at": None,
        "totp_last_step": None,
    }
    repo = FakeAuthRepository(user)
    clock = FakeClock()
    notifier = FakeNotifier()
    service = PasswordService(
        FakeAuthWorkFactory(repo),
        hasher,
        TokenGenerator(),
        clock,
        notifier,
        TTL,
        "https://front.test",
        "/reset-password",
    )
    return service, repo, clock, notifier


def token_from(link: str) -> str:
    return parse_qs(urlparse(link).query)["token"][0]


async def open_session(repo: FakeAuthRepository, clock: FakeClock, marker: bytes) -> None:
    now = clock.now()
    await repo.create_session(repo.user["id"], marker, now, now + timedelta(days=1), "", "")


async def test_request_returns_link_only_for_registered_email(
    password_setup: tuple[PasswordService, FakeAuthRepository, FakeClock, FakeNotifier],
) -> None:
    service, repo, _, _ = password_setup
    delivery = await service.request_reset(" ANA@EXAMPLE.COM ", "127.0.0.1", "pytest")
    assert delivery is not None
    assert delivery.email == "ana@example.com"
    assert delivery.link.startswith("https://front.test/reset-password?token=")
    token = token_from(delivery.link)
    assert service.tokens.digest(token) in repo.reset_tokens
    assert token not in str(repo.reset_tokens)
    assert repo.events[-1]["result"] == "requested"

    missing = await service.request_reset("missing@example.com", "127.0.0.1", "pytest")
    assert missing is None
    assert len(repo.reset_tokens) == 1
    assert repo.events[-1]["result"] == "unknown_email"


async def test_new_request_invalidates_previous_token(
    password_setup: tuple[PasswordService, FakeAuthRepository, FakeClock, FakeNotifier],
) -> None:
    service, repo, _, _ = password_setup
    first = await service.request_reset("ana@example.com", "", "")
    second = await service.request_reset("ana@example.com", "", "")
    assert first is not None and second is not None
    first_digest = service.tokens.digest(token_from(first.link))
    assert repo.reset_tokens[first_digest]["invalidated_at"] is not None
    with pytest.raises(AppError) as caught:
        await service.confirm_reset(token_from(first.link), "FreshPassword123", "", "")
    assert caught.value.code == ErrorCode.PASSWORD_RESET_INVALID
    await service.confirm_reset(token_from(second.link), "FreshPassword123", "", "")


async def test_confirm_consumes_token_and_revokes_all_sessions(
    password_setup: tuple[PasswordService, FakeAuthRepository, FakeClock, FakeNotifier],
) -> None:
    service, repo, clock, _ = password_setup
    await open_session(repo, clock, b"first")
    await open_session(repo, clock, b"second")
    delivery = await service.request_reset("ana@example.com", "", "")
    assert delivery is not None
    token = token_from(delivery.link)

    await service.confirm_reset(token, "FreshPassword123", "127.0.0.1", "pytest")

    assert service.hasher.verify("FreshPassword123", repo.user["password_hash"])
    assert repo.reset_tokens[service.tokens.digest(token)]["used_at"] is not None
    assert all(row["revoked_at"] is not None for row in repo.sessions.values())
    assert repo.events[-1]["result"] == "success"
    with pytest.raises(AppError) as caught:
        await service.confirm_reset(token, "AnotherPassword123", "", "")
    assert caught.value.code == ErrorCode.PASSWORD_RESET_INVALID


async def test_expired_token_is_rejected(
    password_setup: tuple[PasswordService, FakeAuthRepository, FakeClock, FakeNotifier],
) -> None:
    service, repo, clock, _ = password_setup
    delivery = await service.request_reset("ana@example.com", "", "")
    assert delivery is not None
    clock.advance(TTL + 1)
    with pytest.raises(AppError) as caught:
        await service.confirm_reset(token_from(delivery.link), "FreshPassword123", "", "")
    assert caught.value.code == ErrorCode.PASSWORD_RESET_INVALID
    assert repo.events[-1]["result"] == "invalid_token"


async def test_weak_password_is_rejected_without_consuming_the_token(
    password_setup: tuple[PasswordService, FakeAuthRepository, FakeClock, FakeNotifier],
) -> None:
    service, repo, _, _ = password_setup
    delivery = await service.request_reset("ana@example.com", "", "")
    assert delivery is not None
    with pytest.raises(AppError) as caught:
        await service.confirm_reset(token_from(delivery.link), "short", "", "")
    assert caught.value.code == ErrorCode.VALIDATION_ERROR
    assert repo.reset_tokens[service.tokens.digest(token_from(delivery.link))]["used_at"] is None


async def test_change_rejects_wrong_current_password_without_side_effects(
    password_setup: tuple[PasswordService, FakeAuthRepository, FakeClock, FakeNotifier],
) -> None:
    service, repo, clock, _ = password_setup
    await open_session(repo, clock, b"current")
    with pytest.raises(AppError) as caught:
        await service.change_password(
            repo.user["id"], "WrongPassword123", "FreshPassword123", "", ""
        )
    assert caught.value.code == ErrorCode.INVALID_CURRENT_PASSWORD
    assert service.hasher.verify("Password123", repo.user["password_hash"])
    assert all(row["revoked_at"] is None for row in repo.sessions.values())
    assert repo.events[-1]["result"] == "wrong_password"


async def test_change_revokes_sessions_and_pending_reset_tokens(
    password_setup: tuple[PasswordService, FakeAuthRepository, FakeClock, FakeNotifier],
) -> None:
    service, repo, clock, _ = password_setup
    await open_session(repo, clock, b"current")
    delivery = await service.request_reset("ana@example.com", "", "")
    assert delivery is not None
    pending = service.tokens.digest(token_from(delivery.link))

    await service.change_password(
        repo.user["id"], "Password123", "FreshPassword123", "127.0.0.1", "pytest"
    )

    assert service.hasher.verify("FreshPassword123", repo.user["password_hash"])
    assert repo.reset_tokens[pending]["invalidated_at"] is not None
    assert all(row["revoked_at"] is not None for row in repo.sessions.values())
    assert repo.events[-1]["result"] == "success"


async def test_delivery_failure_is_logged_not_raised(
    password_setup: tuple[PasswordService, FakeAuthRepository, FakeClock, FakeNotifier],
) -> None:
    service, _, _, notifier = password_setup
    notifier.failure = RuntimeError("provider down")
    delivery = await service.request_reset("ana@example.com", "", "")
    assert delivery is not None
    await service.deliver(delivery)


def test_http_schema_requires_matching_confirmation_and_policy() -> None:
    with pytest.raises(ValidationError):
        PasswordResetConfirmIn(
            token="token", new_password="Password123", confirm_password="Password124"
        )
    with pytest.raises(ValidationError):
        PasswordChangeIn(
            current_password="Password123", new_password="short", confirm_password="short"
        )
    with pytest.raises(ValidationError):
        PasswordChangeIn(
            current_password="", new_password="Password123", confirm_password="Password123"
        )
