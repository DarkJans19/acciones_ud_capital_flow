"""Real email channel sender over the Brevo transactional API (RF-26, 14.15).

Uses HTTPS (port 443) instead of SMTP so it works on hosts that block
outbound SMTP ports (25/465/587), such as Render's free tier.
"""

import httpx

from acciones_ud.market_data.domain.entities import Notification, Recipient
from acciones_ud.market_data.domain.notification_templates import (
    DEFAULT_FRONTEND_URL,
    render_notification,
)
from acciones_ud.market_data.domain.notifications import NoDestinationError

API_BASE = "https://api.brevo.com"


def build_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=API_BASE,
        timeout=httpx.Timeout(10),
        follow_redirects=False,
    )


class BrevoEmailSender:
    channel = "email"

    def __init__(
        self,
        api_key: str,
        from_addr: str,
        from_name: str = "Acciones UD",
        client: httpx.AsyncClient | None = None,
        frontend_url: str = DEFAULT_FRONTEND_URL,
    ) -> None:
        self.api_key = api_key
        self.from_addr = from_addr
        self.from_name = from_name
        self.client = client
        self.frontend_url = frontend_url

    async def send(self, recipient: Recipient, notification: Notification) -> None:
        if recipient.email is None:
            raise NoDestinationError("recipient has no email address")
        content = render_notification(notification, self.frontend_url)
        payload = {
            "sender": {"email": self.from_addr, "name": self.from_name},
            "to": [{"email": recipient.email}],
            "subject": content.subject,
            "textContent": content.email_text,
            "htmlContent": content.email_html,
        }
        headers = {"api-key": self.api_key, "accept": "application/json"}
        if self.client is not None:
            response = await self.client.post("/v3/smtp/email", json=payload, headers=headers)
            response.raise_for_status()
            return
        async with build_client() as client:
            response = await client.post("/v3/smtp/email", json=payload, headers=headers)
            response.raise_for_status()
