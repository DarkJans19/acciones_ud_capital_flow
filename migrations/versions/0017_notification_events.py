"""RF-33/RFP-11 revision 0017: repair the notification event vocabulary.

Every event type an investor can enable in ``notification_preferences`` must be
insertable in ``notifications``. Revisions 0009, 0011 and 0013 rebuilt
``notifications_event_type_check`` from hardcoded lists that dropped
``balance_changes`` and never admitted ``order_executions``/``order_updates``,
so those alerts failed with a check violation and were logged as best-effort
warnings without retry.

Downgrade restores the narrower vocabulary. Rows using the removed types are
deleted first because the previous check rejects them.
"""

from alembic import op

revision = "0017_notification_events"
down_revision = "0016_director_control_grants"
branch_labels = None
depends_on = None

PREVIOUS = (
    "market_open",
    "market_close",
    "proposals",
    "approval_requests",
    "price_changes",
    "execution_confirmations",
    "daily_summary",
    "broker_link_updates",
    "proposal_updates",
    "market_schedule_changes",
    "admin_announcement",
)
EVENTS = PREVIOUS + ("balance_changes", "order_executions", "order_updates")
REMOVED = ("balance_changes", "order_executions", "order_updates")


def vocabulary(values: tuple[str, ...]) -> str:
    return ",".join(f"'{value}'" for value in values)


def replace_check(values: tuple[str, ...]) -> None:
    op.execute("ALTER TABLE notifications DROP CONSTRAINT notifications_event_type_check")
    op.execute(
        "ALTER TABLE notifications ADD CONSTRAINT notifications_event_type_check "
        f"CHECK (event_type IN ({vocabulary(values)}))"
    )


def upgrade() -> None:
    replace_check(EVENTS)


def downgrade() -> None:
    op.execute(f"DELETE FROM notifications WHERE event_type IN ({vocabulary(REMOVED)})")
    replace_check(PREVIOUS)
