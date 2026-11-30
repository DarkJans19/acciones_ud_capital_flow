"""Outbound notification senders. Email and Telegram log when unconfigured."""

import logging

from acciones_ud.market_data.domain.entities import Notification, Recipient
from acciones_ud.market_data.domain.notification_templates import (
    DEFAULT_FRONTEND_URL,
    render_notification,
)
from acciones_ud.market_data.domain.notifications import IN_APP

logger = logging.getLogger(__name__)


class LogEmailSender:
    channel = "email"

    def __init__(self, frontend_url: str = DEFAULT_FRONTEND_URL) -> None:
        self.frontend_url = frontend_url

    async def send(self, recipient: Recipient, notification: Notification) -> None:
        content = render_notification(notification, self.frontend_url)
        logger.info(
            "email notification %s for %s subject=%s",
            notification.id,
            recipient.user_id,
            content.subject,
        )


class SimulatedSmsSender:
    channel = "sms"

    async def send(self, recipient: Recipient, notification: Notification) -> None:
        content = render_notification(notification)
        logger.info(
            "sms notification %s for %s text=%s",
            notification.id,
            recipient.user_id,
            content.sms_text,
        )


class LogTelegramSender:
    channel = "telegram"

    def __init__(self, frontend_url: str = DEFAULT_FRONTEND_URL) -> None:
        self.frontend_url = frontend_url

    async def send(self, recipient: Recipient, notification: Notification) -> None:
        content = render_notification(notification, self.frontend_url)
        logger.info(
            "telegram notification %s for %s title=%s",
            notification.id,
            recipient.user_id,
            content.title,
        )


class InAppSender:
    channel = IN_APP

    async def send(self, recipient: Recipient, notification: Notification) -> None:
        return None


def default_senders() -> list[LogEmailSender | SimulatedSmsSender | LogTelegramSender]:
    return [LogEmailSender(), SimulatedSmsSender(), LogTelegramSender()]
