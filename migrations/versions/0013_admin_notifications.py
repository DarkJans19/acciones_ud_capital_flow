"""RF-26: allow administrative broadcast notifications."""

from alembic import op

revision = "0013_admin_notifications"
down_revision = "0012_admin_compliance_bi"
branch_labels = None
depends_on = None

EVENTS = (
    "'market_open','market_close','proposals','approval_requests','price_changes',"
    "'execution_confirmations','daily_summary','broker_link_updates','proposal_updates',"
    "'market_schedule_changes'"
)
PREVIOUS_ACTIONS = (
    "administrator_created",
    "broker_activated",
    "premium_changed",
    "role_assignment_created",
    "role_assignment_updated",
    "role_assignment_revoked",
    "role_assignment_cancelled",
    "role_permission_added",
    "role_permission_removed",
    "kyc_reconciled",
    "fee_version_created",
    "fee_version_canceled",
    "trading_halt_activated",
    "trading_halt_released",
    "account_restricted",
    "account_rehabilitated",
    "compliance_report_generated",
    "market_default_schedule_set",
    "market_default_schedule_cleared",
    "schedule_override_created",
    "schedule_override_updated",
    "schedule_override_deleted",
)
ACTIONS = (*PREVIOUS_ACTIONS, "admin_notification_sent")
PREVIOUS_TARGETS = ("user", "role", "fee_version", "market", "trading_halt")
TARGETS = (*PREVIOUS_TARGETS, "notification")


def _notification_constraint(extra: str) -> None:
    op.execute("ALTER TABLE notifications DROP CONSTRAINT notifications_event_type_check")
    op.execute(
        "ALTER TABLE notifications ADD CONSTRAINT notifications_event_type_check "
        f"CHECK (event_type IN ({EVENTS}{extra}))"
    )


def _audit_constraints(actions: tuple[str, ...], targets: tuple[str, ...]) -> None:
    for name, column, values in (
        ("ck_admin_audit_action", "action", actions),
        ("ck_admin_audit_target_type", "target_type", targets),
    ):
        quoted = ",".join(f"'{value}'" for value in values)
        op.execute(f"ALTER TABLE admin_audit_log DROP CONSTRAINT {name}")
        op.execute(
            f"ALTER TABLE admin_audit_log ADD CONSTRAINT {name} CHECK ({column} IN ({quoted}))"
        )


def upgrade() -> None:
    _notification_constraint(",'admin_announcement'")
    _audit_constraints(ACTIONS, TARGETS)


def downgrade() -> None:
    op.execute("DROP TRIGGER trg_admin_audit_log_immutable ON admin_audit_log")
    op.execute("DELETE FROM admin_audit_log WHERE action = 'admin_notification_sent'")
    op.execute(
        "CREATE TRIGGER trg_admin_audit_log_immutable BEFORE UPDATE OR DELETE "
        "ON admin_audit_log FOR EACH ROW EXECUTE FUNCTION admin_audit_log_immutable()"
    )
    _audit_constraints(PREVIOUS_ACTIONS, PREVIOUS_TARGETS)
    op.execute("DELETE FROM notifications WHERE event_type = 'admin_announcement'")
    _notification_constraint("")
