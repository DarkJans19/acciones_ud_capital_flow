"""RF-02: single-use password reset tokens and authentication audit kinds."""

import sqlalchemy as sa
from alembic import op

revision = "0014_password_reset"
down_revision = "0013_admin_notifications"
branch_labels = None
depends_on = None

KINDS = "'login','mfa_verify','password_reset','password_change'"
RESULTS = (
    "'success','unknown_email','wrong_password',"
    "'invalid_totp','replayed_totp','invalid_recovery_code',"
    "'expired_challenge','invalid_challenge',"
    "'attempt_limit_exceeded','requested','invalid_token'"
)


def upgrade() -> None:
    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("invalidated_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_password_reset_user",
        "password_reset_tokens",
        ["user_id"],
        postgresql_where=sa.text("used_at is null and invalidated_at is null"),
    )
    op.execute('ALTER TABLE "password_reset_tokens" ENABLE ROW LEVEL SECURITY')
    op.execute("ALTER TABLE auth_events DROP CONSTRAINT auth_events_kind_check")
    op.execute(
        f"ALTER TABLE auth_events ADD CONSTRAINT auth_events_kind_check CHECK (kind IN ({KINDS}))"
    )
    op.execute("ALTER TABLE auth_events DROP CONSTRAINT auth_events_result_check")
    op.execute(
        "ALTER TABLE auth_events ADD CONSTRAINT auth_events_result_check "
        f"CHECK (result IN ({RESULTS}))"
    )


def downgrade() -> None:
    # The table is append-only; disable its guard only to drop the new kinds.
    op.execute("ALTER TABLE auth_events DISABLE TRIGGER auth_events_admin_immutable")
    op.execute("DELETE FROM auth_events WHERE kind IN ('password_reset','password_change')")
    op.execute("ALTER TABLE auth_events ENABLE TRIGGER auth_events_admin_immutable")
    op.execute("ALTER TABLE auth_events DROP CONSTRAINT auth_events_result_check")
    op.execute(
        "ALTER TABLE auth_events ADD CONSTRAINT auth_events_result_check "
        "CHECK (result IN ('success','unknown_email','wrong_password',"
        "'invalid_totp','replayed_totp','invalid_recovery_code',"
        "'expired_challenge','invalid_challenge',"
        "'attempt_limit_exceeded'))"
    )
    op.execute("ALTER TABLE auth_events DROP CONSTRAINT auth_events_kind_check")
    op.execute(
        "ALTER TABLE auth_events ADD CONSTRAINT auth_events_kind_check "
        "CHECK (kind IN ('login','mfa_verify'))"
    )
    op.drop_index("ix_password_reset_user", table_name="password_reset_tokens")
    op.drop_table("password_reset_tokens")
