"""RF-02: single-use password reset token rules (pure)."""

from datetime import datetime


def usable(
    expires_at: datetime,
    used_at: datetime | None,
    invalidated_at: datetime | None,
    now: datetime,
) -> bool:
    """A reset token is usable only once and only before it expires."""
    return used_at is None and invalidated_at is None and expires_at > now
