"""Real email channel sender over the Brevo transactional API (RF-26, 14.15).

Uses HTTPS (port 443) instead of SMTP so it works on hosts that block
outbound SMTP ports (25/465/587), such as Render's free tier.
"""

import httpx

from acciones_ud.market_data.domain.entities import Notification, Recipient
from acciones_ud.market_data.domain.notifications import NoDestinationError

API_BASE = "https://api.brevo.com"


def _body(notification: Notification) -> str:
    lines = [f"Event: {notification.event_type}"]
    for key in sorted(notification.payload):
        lines.append(f"{key}: {notification.payload[key]}")
    return "\n".join(lines)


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
    ) -> None:
        self.api_key = api_key
        self.from_addr = from_addr
        self.from_name = from_name
        self.client = client

    async def send(self, recipient: Recipient, notification: Notification) -> None:
        if recipient.email is None:
            raise NoDestinationError("recipient has no email address")
        payload = {
            "sender": {"email": self.from_addr, "name": self.from_name},
            "to": [{"email": recipient.email}],
            "subject": f"Acciones UD: {notification.event_type}",
            "textContent": _body(notification),
        }
        headers = {"api-key": self.api_key, "accept": "application/json"}
        if self.client is not None:
            response = await self.client.post("/v3/smtp/email", json=payload, headers=headers)
            response.raise_for_status()
            return
        async with build_client() as client:
            response = await client.post("/v3/smtp/email", json=payload, headers=headers)
            response.raise_for_status()
