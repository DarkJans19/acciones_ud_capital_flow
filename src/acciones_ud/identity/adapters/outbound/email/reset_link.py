"""RF-02: password reset link delivery over the configured email channel."""

import logging
from email.message import EmailMessage
from html import escape

import aiosmtplib
import httpx

logger = logging.getLogger(__name__)

BREVO_API_BASE = "https://api.brevo.com"
SUBJECT = "Acciones UD: restablece tu contraseña"


def render_text(link: str, ttl_minutes: int) -> str:
    return (
        "Recibimos una solicitud para restablecer la contraseña de tu cuenta de Acciones UD.\n\n"
        f"Abre este enlace para crear una contraseña nueva: {link}\n\n"
        f"El enlace vence en {ttl_minutes} minutos y solo puede usarse una vez. "
        "Si no solicitaste el cambio, ignora este correo; tu contraseña actual sigue vigente."
    )


def render_html(link: str, ttl_minutes: int) -> str:
    safe = escape(link, quote=True)
    return (
        "<p>Recibimos una solicitud para restablecer la contraseña de tu cuenta de Acciones UD.</p>"
        f'<p><a href="{safe}">Crear una contraseña nueva</a></p>'
        f"<p>El enlace vence en {ttl_minutes} minutos y solo puede usarse una vez. "
        "Si no solicitaste el cambio, ignora este correo; tu contraseña actual sigue vigente.</p>"
    )


class LogResetLinkSender:
    """Development fallback. Only logs the secret link outside production."""

    def __init__(self, expose_link: bool) -> None:
        self.expose_link = expose_link

    async def send(self, email: str, link: str) -> None:
        if self.expose_link:
            logger.info("password reset link for %s: %s", email, link)
        else:
            logger.warning(
                "password reset email for %s not delivered: configure BREVO_API_KEY or SMTP_HOST",
                email,
            )


class SmtpResetLinkSender:
    def __init__(
        self,
        host: str,
        port: int,
        user: str | None,
        password: str | None,
        from_addr: str,
        ttl_minutes: int,
    ) -> None:
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.from_addr = from_addr
        self.ttl_minutes = ttl_minutes

    async def send(self, email: str, link: str) -> None:
        message = EmailMessage()
        message["From"] = self.from_addr
        message["To"] = email
        message["Subject"] = SUBJECT
        message.set_content(render_text(link, self.ttl_minutes))
        message.add_alternative(render_html(link, self.ttl_minutes), subtype="html")
        await aiosmtplib.send(
            message,
            hostname=self.host,
            port=self.port,
            username=self.user or None,
            password=self.password or None,
        )


class BrevoResetLinkSender:
    def __init__(
        self,
        api_key: str,
        from_addr: str,
        from_name: str,
        ttl_minutes: int,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key
        self.from_addr = from_addr
        self.from_name = from_name
        self.ttl_minutes = ttl_minutes
        self.client = client

    async def send(self, email: str, link: str) -> None:
        payload = {
            "sender": {"email": self.from_addr, "name": self.from_name},
            "to": [{"email": email}],
            "subject": SUBJECT,
            "textContent": render_text(link, self.ttl_minutes),
            "htmlContent": render_html(link, self.ttl_minutes),
        }
        headers = {"api-key": self.api_key, "accept": "application/json"}
        if self.client is not None:
            response = await self.client.post("/v3/smtp/email", json=payload, headers=headers)
            response.raise_for_status()
            return
        async with httpx.AsyncClient(
            base_url=BREVO_API_BASE,
            timeout=httpx.Timeout(10),
            follow_redirects=False,
        ) as client:
            response = await client.post("/v3/smtp/email", json=payload, headers=headers)
            response.raise_for_status()
