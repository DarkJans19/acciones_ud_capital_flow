"""RF-26: bridge administrative broadcasts into the market_data notifier."""

from acciones_ud.admin.domain.notification_broadcast import (
    EVENT_TYPE,
    BroadcastRecipient,
    DeliveryCount,
)
from acciones_ud.market_data.application.notifier import Notifier
from acciones_ud.market_data.domain.entities import Recipient
from acciones_ud.market_data.domain.ports import NotificationWorkFactory


class MarketDataBroadcastSender:
    def __init__(self, notifier: Notifier, uow: NotificationWorkFactory) -> None:
        self.notifier, self.uow = notifier, uow

    async def send(
        self,
        recipients: list[BroadcastRecipient],
        channels: tuple[str, ...],
        payload: dict[str, object],
    ) -> dict[str, DeliveryCount]:
        market_recipients = [
            Recipient(
                user_id=recipient.user_id,
                channels=frozenset(channels),
                email=recipient.email,
                telegram_chat_id=recipient.telegram_chat_id,
            )
            for recipient in recipients
        ]
        created = await self.notifier.notify(market_recipients, EVENT_TYPE, payload)
        async with self.uow() as work:
            summary = await work.notifications.delivery_summary(
                [notification.id for notification in created]
            )
        return {
            channel: DeliveryCount(
                sent=int(values.get("sent", 0)),
                failed=int(values.get("failed", 0)),
                pending=int(values.get("pending", 0)),
            )
            for channel, values in summary.items()
        }
