"""MOD-01/MOD-07 revision 0016: director KPI/control grants and compliance control.

Director reads the administration overview (KPI plus pending broker directory)
and controls fee versions; auditor_analyst controls compliance actions. The
closed allowlist in ``ADMIN_PERMISSION_ROLES`` admits exactly these grants.

Downgrade only removes the rows it added; direct RBAC grants made later for the
same pairs are indistinguishable and are removed too.
"""

from alembic import op

revision = "0016_director_control_grants"
down_revision = "0015_staff_roles_panels"
branch_labels = None
depends_on = None

GRANTS = (
    ("director", "admin:bi"),
    ("director", "admin:fees"),
    ("director", "admin:users:read"),
    ("auditor_analyst", "admin:compliance"),
)


def upgrade() -> None:
    values = ",".join(f"('{role}','{permission}')" for role, permission in GRANTS)
    op.execute(
        f"INSERT INTO role_permissions(role_code,permission_code) VALUES {values} "
        "ON CONFLICT DO NOTHING"
    )


def downgrade() -> None:
    for role, permission in GRANTS:
        op.execute(
            "DELETE FROM role_permissions "
            f"WHERE role_code = '{role}' AND permission_code = '{permission}'"
        )
