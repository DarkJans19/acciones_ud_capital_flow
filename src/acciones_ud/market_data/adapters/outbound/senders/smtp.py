"""Real email channel sender over SMTP (RF-26, criterion 14.15)."""

from email.message import EmailMessage

import aiosmtplib

from acciones_ud.market_data.domain.entities import Notification, Recipient
from acciones_ud.market_data.domain.notification_templates import (
    DEFAULT_FRONTEND_URL,
    render_notification,
)
from acciones_ud.market_data.domain.notifications import NoDestinationError


class SmtpEmailSender:
    channel = "email"

    def __init__(
        self,
        host: str,
        port: int,
        user: str | None,
        password: str | None,
        from_addr: str,
        frontend_url: str = DEFAULT_FRONTEND_URL,
    ) -> None:
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.from_addr = from_addr
        self.frontend_url = frontend_url

    async def send(self, recipient: Recipient, notification: Notification) -> None:
        if recipient.email is None:
            raise NoDestinationError("recipient has no email address")
        content = render_notification(notification, self.frontend_url)
        message = EmailMessage()
        message["From"] = self.from_addr
        message["To"] = recipient.email
        message["Subject"] = content.subject
        message.set_content(content.email_text)
        message.add_alternative(content.email_html, subtype="html")
        await aiosmtplib.send(
            message,
            hostname=self.host,
            port=self.port,
            username=self.user or None,
            password=self.password or None,
        )
