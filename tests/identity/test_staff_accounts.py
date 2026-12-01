"""RF-03/RF-44: administrative staff creation with TOTP provisioning."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import pyotp
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from acciones_ud.config.settings import Settings
from acciones_ud.identity.adapters.inbound.http.deps import get_current_user
from acciones_ud.identity.adapters.outbound.security.cipher import SecretCipher
from acciones_ud.identity.adapters.outbound.security.passwords import PasswordHasher
from acciones_ud.identity.adapters.outbound.security.totp import TotpProvider
from acciones_ud.identity.application.register import RegistrationService
from acciones_ud.identity.domain.audit import AuditAction, AuditEntry
from acciones_ud.identity.domain.models import CurrentUser
from acciones_ud.identity.domain.ports import IdentityUnitOfWork
from acciones_ud.main import create_app
from acciones_ud.shared.domain.clock import SystemClock
from tests.identity.test_registration_security import payload

STAFF_ROLES = ("administrator", "auditor_analyst", "director")


class FakeUsers:
    def __init__(self) -> None:
        self.records: list[tuple[dict[str, object], str | None]] = []

    async def insert(self, user: dict[str, object], role: str | None) -> UUID:
        self.records.append((user, role))
        return uuid4()


class FakeAudit:
    def __init__(self) -> None:
        self.entries: list[AuditEntry] = []

    async def append(self, entry: AuditEntry) -> None:
        self.entries.append(entry)


class FakeInterests:
    async def known_interests(self) -> list[str]:
        return []


def setup() -> tuple[RegistrationService, FakeUsers, FakeAudit, SecretCipher]:
    users, audit, interests = FakeUsers(), FakeAudit(), FakeInterests()

    class Work:
        pass

    Work.users = users  # type: ignore[attr-defined]
    Work.audit = audit  # type: ignore[attr-defined]
    Work.interests = interests  # type: ignore[attr-defined]

    @asynccontextmanager
    async def uow() -> AsyncIterator[IdentityUnitOfWork]:
        yield Work()  # type: ignore[misc]

    cipher = SecretCipher(Fernet.generate_key().decode())
    service = RegistrationService(
        uow, PasswordHasher(), SystemClock(), cipher=cipher, totp=TotpProvider()
    )
    return service, users, audit, cipher


@pytest.mark.parametrize("role", STAFF_ROLES)
async def test_create_staff_provisions_totp_and_audits(role: str) -> None:
    service, users, audit, cipher = setup()

    result = await service.create_staff(
        role, {**payload(), "email": f"{role}@example.com"}, uuid4()
    )

    user, assignment = users.records[0]
    assert assignment == role
    assert result["role"] == role
    assert "totp_confirmed_at" not in user
    assert user["totp_secret_enc"] != result["totp_secret"]
    assert cipher.decrypt(str(user["totp_secret_enc"])) == result["totp_secret"]
    assert pyotp.TOTP(str(result["totp_secret"])).now()
    assert str(result["otpauth_uri"]).startswith("otpauth://totp/")
    entry = audit.entries[0]
    assert entry.action == AuditAction.STAFF_ACCOUNT_CREATED
    assert entry.payload == {"role": role}


async def test_legacy_administrator_creation_keeps_lazy_enrollment() -> None:
    service, users, audit, _ = setup()

    result = await service.create_administrator(
        {**payload(), "email": "legacy@example.com"}, uuid4()
    )

    user, assignment = users.records[0]
    assert assignment == "administrator"
    assert set(result) == {"user_id", "account_status"}
    assert user["totp_secret_enc"] is None
    entry = audit.entries[0]
    assert entry.action == AuditAction.ADMINISTRATOR_CREATED
    assert entry.payload == {}


def client_for(
    settings: Settings,
    service: RegistrationService,
    *,
    roles: frozenset[str] = frozenset({"administrator"}),
    permissions: frozenset[str] = frozenset({"admin:users"}),
    authenticated: bool = True,
) -> TestClient:
    app = create_app(settings)
    app.state.registration_service = service
    if authenticated:
        current = CurrentUser(
            uuid4(), uuid4(), "admin@example.com", "active", False, roles, permissions
        )
        app.dependency_overrides[get_current_user] = lambda: current
    return TestClient(app)


def test_staff_endpoint_returns_the_enrollment_secret(api_settings: Settings) -> None:
    service, users, _, cipher = setup()
    client = client_for(api_settings, service)

    response = client.post(
        "/api/v1/admin/users/staff", json={**payload(), "role": "director"}
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert set(body) == {
        "user_id",
        "account_status",
        "role",
        "totp_secret",
        "otpauth_uri",
    }
    assert body["role"] == "director" and body["account_status"] == "active"
    assert users.records[0][1] == "director"
    assert cipher.decrypt(str(users.records[0][0]["totp_secret_enc"])) == body["totp_secret"]


@pytest.mark.parametrize("role", STAFF_ROLES)
def test_staff_endpoint_accepts_every_staff_role(api_settings: Settings, role: str) -> None:
    service, users, _, _ = setup()

    response = client_for(api_settings, service).post(
        "/api/v1/admin/users/staff",
        json={**payload(), "role": role, "email": f"{role}@example.com"},
    )

    assert response.status_code == 201, response.text
    assert users.records[0][1] == role


def test_staff_endpoint_rejects_an_unknown_role(api_settings: Settings) -> None:
    service, users, _, _ = setup()

    response = client_for(api_settings, service).post(
        "/api/v1/admin/users/staff", json={**payload(), "role": "auditor"}
    )

    assert response.status_code == 422
    assert users.records == []


def test_staff_endpoint_requires_the_administrator_role(api_settings: Settings) -> None:
    service, users, _, _ = setup()

    response = client_for(
        api_settings, service, roles=frozenset({"investor"})
    ).post("/api/v1/admin/users/staff", json={**payload(), "role": "director"})

    assert response.status_code == 403
    assert users.records == []


def test_staff_endpoint_requires_its_permission(api_settings: Settings) -> None:
    service, _, _, _ = setup()

    response = client_for(
        api_settings, service, permissions=frozenset({"admin:rbac"})
    ).post("/api/v1/admin/users/staff", json={**payload(), "role": "director"})

    assert response.status_code == 403


def test_staff_endpoint_requires_authentication(api_settings: Settings) -> None:
    service, _, _, _ = setup()

    response = client_for(api_settings, service, authenticated=False).post(
        "/api/v1/admin/users/staff", json={**payload(), "role": "director"}
    )

    assert response.status_code == 401


def test_legacy_administrator_endpoint_does_not_expose_the_secret(
    api_settings: Settings,
) -> None:
    service, users, _, _ = setup()

    response = client_for(api_settings, service).post(
        "/api/v1/admin/users/administrators", json=payload()
    )

    assert response.status_code == 201
    assert set(response.json()) == {"user_id", "account_status"}
    assert users.records[0][1] == "administrator"


def test_staff_contract_is_documented(api_settings: Settings) -> None:
    service, _, _, _ = setup()
    document = client_for(api_settings, service).get("/openapi.json").json()

    assert "StaffCreateIn" in document["components"]["schemas"]
    schema = document["components"]["schemas"]["StaffRegistrationOut"]
    assert "totp_secret" in schema["properties"]


@pytest.mark.db
async def test_staff_creation_persists_the_ciphertext_role_and_audit(
    db_session: AsyncSession,
) -> None:
    import sqlalchemy as sa

    from acciones_ud.identity.adapters.outbound.persistence.audit_log_repository import (
        AuditLogRepository,
    )
    from acciones_ud.identity.adapters.outbound.persistence.interest_catalog_repository import (
        InterestCatalogRepository,
    )
    from acciones_ud.identity.adapters.outbound.persistence.user_repository import UserRepository

    actor = (await db_session.execute(sa.text("SELECT id FROM users LIMIT 1"))).scalar_one()

    class Work:
        pass

    Work.users = UserRepository(db_session)  # type: ignore[arg-type, attr-defined]
    Work.audit = AuditLogRepository(db_session)  # type: ignore[arg-type, attr-defined]
    Work.interests = InterestCatalogRepository(db_session)  # type: ignore[arg-type, attr-defined]

    @asynccontextmanager
    async def uow() -> AsyncIterator[IdentityUnitOfWork]:
        yield Work()  # type: ignore[misc]

    cipher = SecretCipher(Fernet.generate_key().decode())
    service = RegistrationService(
        uow, PasswordHasher(), SystemClock(), cipher=cipher, totp=TotpProvider()
    )

    result = await service.create_staff(
        "director", {**payload(), "email": "director-db@example.com"}, actor
    )

    row = (
        await db_session.execute(
            sa.text(
                "SELECT totp_secret_enc, totp_confirmed_at FROM users WHERE id = :user_id"
            ),
            {"user_id": result["user_id"]},
        )
    ).one()
    assert row.totp_confirmed_at is None
    assert cipher.decrypt(row.totp_secret_enc) == result["totp_secret"]
    role = (
        await db_session.execute(
            sa.text("SELECT role_code FROM role_assignments WHERE user_id = :user_id"),
            {"user_id": result["user_id"]},
        )
    ).scalar_one()
    assert role == "director"
    entry = (
        await db_session.execute(
            sa.text(
                "SELECT action, payload FROM admin_audit_log "
                "WHERE target_id = :user_id ORDER BY occurred_at DESC LIMIT 1"
            ),
            {"user_id": str(result["user_id"])},
        )
    ).one()
    assert entry.action == "staff_account_created"
    assert entry.payload == {"role": "director"}
