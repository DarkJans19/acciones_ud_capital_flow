"""RF-03/RF-44: staff role vocabulary and closed panel grants (revision 0015)."""

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

pytestmark = pytest.mark.db

ROLES = {"investor", "broker", "administrator", "director", "auditor_analyst"}
AUDITOR_ANALYST = {
    "admin:audit",
    "admin:audit:log",
    "admin:compliance",
    "admin:compliance:read",
    "admin:bi",
    "admin:users:read",
}
DIRECTOR = {
    "admin:commissions",
    "admin:fees",
    "admin:fees:read",
    "admin:bi",
    "admin:users:read",
}
ADMINISTRATOR_NEW = {"admin:audit:log", "admin:users:read", "admin:fees:read"}


async def admin_grants(db_session: AsyncSession) -> dict[str, set[str]]:
    rows = (
        await db_session.execute(
            sa.text(
                "SELECT role_code, permission_code FROM role_permissions "
                "WHERE permission_code LIKE 'admin:%'"
            )
        )
    ).all()
    grants: dict[str, set[str]] = {}
    for role, permission in rows:
        grants.setdefault(str(role), set()).add(str(permission))
    return grants


async def test_staff_roles_replace_auditor_and_analyst(db_session: AsyncSession) -> None:
    roles = set((await db_session.execute(sa.text("SELECT code FROM roles"))).scalars().all())

    assert roles == ROLES
    assert not roles.intersection({"auditor", "analyst"})


async def test_staff_role_grants_match_the_approved_matrix(
    db_session: AsyncSession,
) -> None:
    grants = await admin_grants(db_session)

    assert grants["auditor_analyst"] == AUDITOR_ANALYST
    assert grants["director"] == DIRECTOR
    assert ADMINISTRATOR_NEW <= grants["administrator"]
    unavailable = {"admin:users", "admin:halts", "admin:markets", "admin:rbac"}
    assert not grants["auditor_analyst"].intersection(
        unavailable | {"admin:fees", "admin:commissions"}
    )
    assert not grants["director"].intersection(
        unavailable
        | {"admin:audit", "admin:audit:log", "admin:compliance", "admin:compliance:read"}
    )
    assert set(grants) <= ROLES


async def test_staff_audit_action_is_allowed(db_session: AsyncSession) -> None:
    definition = (
        await db_session.execute(
            sa.text(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE conname = 'ck_admin_audit_action'"
            )
        )
    ).scalar_one()

    assert "staff_account_created" in str(definition)
