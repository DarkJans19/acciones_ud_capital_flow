"""RF-26: administrative notification broadcasts with explicit channels."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from acciones_ud.admin.domain.errors import invalid

Channel = Literal["in_app", "email", "sms", "telegram"]
CHANNELS: tuple[str, ...] = ("in_app", "email", "sms", "telegram")
EVENT_TYPE = "admin_announcement"


@dataclass(frozen=True)
class BroadcastRecipient:
    user_id: UUID
    email: str | None = None
    telegram_chat_id: str | None = None


@dataclass(frozen=True)
class DeliveryCount:
    sent: int = 0
    failed: int = 0
    pending: int = 0


def selected_channels(values: Sequence[str]) -> tuple[str, ...]:
    selected = tuple(sorted(set(values)))
    if not selected or any(value not in CHANNELS for value in selected):
        raise invalid("channels")
    return selected
