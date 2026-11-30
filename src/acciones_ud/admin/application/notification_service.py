"""RF-26: send one administrative announcement to selected users and channels."""

from collections.abc import Sequence
from dataclasses import asdict
from uuid import UUID

from acciones_ud.admin.application.step_up import StepUp
from acciones_ud.admin.domain import audit
from acciones_ud.admin.domain.errors import not_found
from acciones_ud.admin.domain.model import Raw
from acciones_ud.admin.domain.notification_broadcast import (
    DeliveryCount,
    selected_channels,
)
from acciones_ud.admin.domain.ports import (
    AdminWorkFactory,
    BroadcastDirectoryPort,
    BroadcastSenderPort,
)
from acciones_ud.shared.domain.audit_entry import RequestMeta
from acciones_ud.shared.domain.clock import Clock


class NotificationBroadcastService:
    def __init__(
        self,
        uow: AdminWorkFactory,
        directory: BroadcastDirectoryPort,
        sender: BroadcastSenderPort,
        step_up: StepUp,
        clock: Clock,
    ) -> None:
        self.uow, self.directory, self.sender = uow, directory, sender
        self.step_up, self.clock = step_up, clock

    async def broadcast(
        self,
        user_id: UUID | None,
        channels: Sequence[str],
        title: str,
        message: str,
        actor: UUID,
        code: str | None,
        meta: RequestMeta,
    ) -> Raw:
        await self.step_up.verify(actor, code)
        selected = selected_channels(channels)
        if user_id is None:
            recipients = await self.directory.all()
        else:
            recipient = await self.directory.by_id(user_id)
            if recipient is None:
                raise not_found("user")
            recipients = [recipient]
        payload: dict[str, object] = {"title": title, "message": message}
        delivered = await self.sender.send(recipients, selected, payload)
        deliveries = {
            channel: delivered.get(channel, DeliveryCount()) for channel in selected
        }
        now = self.clock.now()
        target = str(user_id) if user_id is not None else "all"
        async with self.uow() as work:
            await work.audit.append(
                audit.build(
                    "admin_notification_sent",
                    actor,
                    "notification",
                    target,
                    {
                        "title": title,
                        "channels": list(selected),
                        "target_user_id": str(user_id) if user_id is not None else None,
                        "recipients": len(recipients),
                        "deliveries": {
                            channel: asdict(count) for channel, count in deliveries.items()
                        },
                    },
                    now,
                    meta,
                )
            )
        return {
            "target_user_id": user_id,
            "recipients": len(recipients),
            "channels": list(selected),
            "deliveries": {channel: asdict(count) for channel, count in deliveries.items()},
        }
