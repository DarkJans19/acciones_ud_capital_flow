"""MOD-01/MOD-07: merged auditor_analyst role, director and panel read permissions.

RF-03/44, RNF-04. The merged role replaces auditor and analyst, so their
assignments move to auditor_analyst before the obsolete roles are removed. A
user that held both roles keeps two auditor_analyst assignments; authorization
is a union, so the duplicate does not change access.

Downgrade is only for disposable databases: it deletes the assignments it
created, the new permissions and the staff audit action rows.
"""

from alembic import op

revision = "0015_staff_roles_panels"
down_revision = "0014_password_reset"
branch_labels = None
depends_on = None

PREVIOUS_ROLES = "'investor','broker','administrator','auditor','analyst'"
ROLES = "'investor','broker','administrator','director','auditor_analyst'"
NEW_PERMISSIONS = ("admin:audit:log", "admin:users:read", "admin:fees:read")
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
    "admin_notification_sent",
)
ACTIONS = (*PREVIOUS_ACTIONS, "staff_account_created")


def roles_constraint(values: str) -> None:
    op.execute("ALTER TABLE roles DROP CONSTRAINT IF EXISTS ck_roles_code")
    op.execute(f"ALTER TABLE roles ADD CONSTRAINT ck_roles_code CHECK (code IN ({values}))")


def audit_action_constraint(actions: tuple[str, ...]) -> None:
    quoted = ",".join(f"'{value}'" for value in actions)
    op.execute("ALTER TABLE admin_audit_log DROP CONSTRAINT ck_admin_audit_action")
    op.execute(
        "ALTER TABLE admin_audit_log ADD CONSTRAINT ck_admin_audit_action "
        f"CHECK (action IN ({quoted}))"
    )


def recreate_audit_guard() -> None:
    op.execute(
        "CREATE TRIGGER trg_admin_audit_log_immutable BEFORE UPDATE OR DELETE "
        "ON admin_audit_log FOR EACH ROW EXECUTE FUNCTION admin_audit_log_immutable()"
    )


def upgrade() -> None:
    op.execute("ALTER TABLE roles DROP CONSTRAINT IF EXISTS ck_roles_code")
    op.execute(
        "INSERT INTO roles(code,name) VALUES ('director','Director'),"
        "('auditor_analyst','Auditor Analyst') ON CONFLICT (code) DO NOTHING"
    )
    op.execute(
        "UPDATE role_assignments SET role_code = 'auditor_analyst' "
        "WHERE role_code IN ('auditor','analyst')"
    )
    for permission in NEW_PERMISSIONS:
        op.execute(
            f"INSERT INTO permissions(code,description) VALUES ('{permission}','{permission}') "
            "ON CONFLICT (code) DO NOTHING"
        )
    op.execute(
        """INSERT INTO role_permissions(role_code,permission_code) VALUES
        ('administrator','admin:audit:log'),
        ('administrator','admin:users:read'),
        ('administrator','admin:fees:read'),
        ('auditor_analyst','admin:audit'),
        ('auditor_analyst','admin:audit:log'),
        ('auditor_analyst','admin:compliance:read'),
        ('auditor_analyst','admin:bi'),
        ('auditor_analyst','admin:users:read'),
        ('director','admin:commissions'),
        ('director','admin:fees:read')
        ON CONFLICT DO NOTHING"""
    )
    op.execute("DELETE FROM role_permissions WHERE role_code IN ('auditor','analyst')")
    op.execute("DELETE FROM roles WHERE code IN ('auditor','analyst')")
    roles_constraint(ROLES)
    audit_action_constraint(ACTIONS)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_admin_audit_log_immutable ON admin_audit_log")
    op.execute("DELETE FROM admin_audit_log WHERE action = 'staff_account_created'")
    recreate_audit_guard()
    audit_action_constraint(PREVIOUS_ACTIONS)
    for permission in NEW_PERMISSIONS:
        op.execute(f"DELETE FROM role_permissions WHERE permission_code = '{permission}'")
        op.execute(f"DELETE FROM permissions WHERE code = '{permission}'")
    op.execute("ALTER TABLE roles DROP CONSTRAINT IF EXISTS ck_roles_code")
    op.execute(
        "DELETE FROM role_assignments WHERE role_code IN ('auditor_analyst','director')"
    )
    op.execute("DELETE FROM role_permissions WHERE role_code IN ('auditor_analyst','director')")
    op.execute("DELETE FROM roles WHERE code IN ('auditor_analyst','director')")
    op.execute(
        "INSERT INTO roles(code,name) VALUES ('auditor','Auditor'),('analyst','Analyst') "
        "ON CONFLICT (code) DO NOTHING"
    )
    op.execute(
        """INSERT INTO role_permissions(role_code,permission_code) VALUES
        ('auditor','admin:audit'),('auditor','admin:compliance:read'),('analyst','admin:bi')
        ON CONFLICT DO NOTHING"""
    )
    roles_constraint(PREVIOUS_ROLES)
