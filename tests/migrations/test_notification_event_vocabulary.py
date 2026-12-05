"""RF-33/RFP-11: every configurable event type must be insertable in notifications."""

import importlib.util
import io
import re
from pathlib import Path
from types import ModuleType

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.ext.asyncio import AsyncSession

from acciones_ud.identity.domain.preferences import EVENT_TYPES

PATH = Path("migrations/versions/0017_notification_events.py")


def render() -> tuple[ModuleType, str]:
    spec = importlib.util.spec_from_file_location("notification_event_vocabulary", PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    buffer = io.StringIO()
    context = MigrationContext.configure(
        dialect_name="postgresql",
        opts={"as_sql": True, "output_buffer": buffer},
    )
    with Operations.context(context):
        module.upgrade()
        module.downgrade()
    return module, buffer.getvalue()


def constraints(sql: str) -> tuple[str, str]:
    upgrade, downgrade = sql.split("DELETE FROM notifications", 1)
    new = upgrade.split("ADD CONSTRAINT notifications_event_type_check", 1)[1]
    restored = downgrade.split("ADD CONSTRAINT notifications_event_type_check", 1)[1]
    return new.split(";", 1)[0], restored.split(";", 1)[0]


def test_migration_widens_the_notifications_vocabulary() -> None:
    _, sql = render()
    added, restored = constraints(sql)

    for event in ("order_executions", "order_updates", "balance_changes"):
        assert f"'{event}'" in added
        assert f"'{event}'" not in restored
    for event in ("admin_announcement", "market_open", "proposal_updates"):
        assert f"'{event}'" in added
        assert f"'{event}'" in restored


def test_every_configurable_event_passes_the_notifications_check() -> None:
    module, _ = render()

    assert set(module.PREVIOUS) <= set(module.EVENTS)
    assert set(EVENT_TYPES) <= set(module.EVENTS)


def test_revision_ids_fit_the_alembic_version_column() -> None:
    pattern = re.compile(r'^revision = "([^"]+)"$', re.MULTILINE)

    for path in sorted(Path("migrations/versions").glob("*.py")):
        match = pattern.search(path.read_text(encoding="utf-8"))
        assert match, path.name
        assert len(match.group(1)) <= 32, f"{path.name}: {match.group(1)}"


@pytest.mark.db
async def test_live_constraint_accepts_every_configurable_event(db_session: AsyncSession) -> None:
    user_id = (await db_session.execute(sa.text("SELECT id FROM users LIMIT 1"))).scalar_one()

    for event in EVENT_TYPES:
        await db_session.execute(
            sa.text(
                "INSERT INTO notifications(id, user_id, event_type, payload) "
                "VALUES (gen_random_uuid(), :user_id, :event, '{}'::jsonb)"
            ),
            {"user_id": user_id, "event": event},
        )
