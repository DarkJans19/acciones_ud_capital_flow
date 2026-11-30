"""Sender selection and no-destination handling (14.15-14.18)."""

import json
from datetime import UTC, datetime
from uuid import uuid4

import aiosmtplib
import httpx
import pytest

from acciones_ud.config.settings import Settings
from acciones_ud.market_data.adapters.outbound.senders.brevo import BrevoEmailSender
from acciones_ud.market_data.adapters.outbound.senders.log import (
    LogEmailSender,
    LogTelegramSender,
    SimulatedSmsSender,
)
from acciones_ud.market_data.adapters.outbound.senders.smtp import SmtpEmailSender
from acciones_ud.market_data.adapters.outbound.senders.telegram import TelegramBotSender
from acciones_ud.market_data.application.notifier import Notifier
from acciones_ud.market_data.composition import build_senders
from acciones_ud.market_data.domain.entities import Notification, Recipient
from acciones_ud.market_data.domain.notification_templates import DEFAULT_FRONTEND_URL
from acciones_ud.market_data.domain.notifications import NoDestinationError
from acciones_ud.market_data.domain.ports import ChannelSender
from tests.support.clock import FakeClock
from tests.support.market_fakes import MemoryNotifications, notification_uow

NOW = datetime(2026, 1, 2, tzinfo=UTC)


def _settings(**overrides: str) -> Settings:
    return Settings(_env_file=None, app_env="test", **overrides)


def _by_channel(senders: list[ChannelSender]) -> dict[str, ChannelSender]:
    return {sender.channel: sender for sender in senders}


def test_log_senders_when_nothing_configured() -> None:
    senders = _by_channel(build_senders(_settings()))
    assert isinstance(senders["email"], LogEmailSender)
    assert isinstance(senders["telegram"], LogTelegramSender)
    assert isinstance(senders["sms"], SimulatedSmsSender)


def test_real_email_sender_when_smtp_host_is_set() -> None:
    senders = _by_channel(
        build_senders(_settings(smtp_host="smtp.example.test", smtp_from="a@example.test"))
    )
    assert isinstance(senders["email"], SmtpEmailSender)
    assert isinstance(senders["telegram"], LogTelegramSender)


def test_real_telegram_sender_when_token_is_set() -> None:
    senders = _by_channel(build_senders(_settings(telegram_bot_token="123:abc")))
    assert isinstance(senders["telegram"], TelegramBotSender)
    assert isinstance(senders["email"], LogEmailSender)


def test_sms_is_always_simulated_even_with_everything_set() -> None:
    senders = _by_channel(
        build_senders(
            _settings(
                smtp_host="smtp.example.test",
                smtp_from="a@example.test",
                telegram_bot_token="123:abc",
            )
        )
    )
    assert isinstance(senders["sms"], SimulatedSmsSender)


async def test_smtp_sender_without_email_raises_no_destination() -> None:
    sender = SmtpEmailSender("smtp.example.test", 587, None, None, "a@example.test")
    notification = Notification(uuid4(), "price_changes", {}, NOW)
    recipient = Recipient(uuid4(), frozenset({"email"}), email=None)
    with pytest.raises(NoDestinationError):
        await sender.send(recipient, notification)


async def test_telegram_sender_without_chat_id_raises_no_destination() -> None:
    sender = TelegramBotSender("123:abc")
    notification = Notification(uuid4(), "price_changes", {}, NOW)
    recipient = Recipient(uuid4(), frozenset({"telegram"}), telegram_chat_id=None)
    with pytest.raises(NoDestinationError):
        await sender.send(recipient, notification)


async def test_dispatch_records_no_destination_and_keeps_in_app() -> None:
    notifications = MemoryNotifications()
    senders = [
        SmtpEmailSender("smtp.example.test", 587, None, None, "a@example.test"),
        TelegramBotSender("123:abc"),
    ]
    notifier = Notifier(notification_uow(notifications), senders, FakeClock(NOW))

    # No email address and no telegram chat id for the enabled external channels.
    recipient = Recipient(
        uuid4(), frozenset({"in_app", "email", "telegram"}), email=None, telegram_chat_id=None
    )
    await notifier.notify([recipient], "price_changes", {"symbol": "AAPL"})

    notification = notifications.items[0]
    stored = {
        channel: value
        for (notification_id, channel), value in notifications.deliveries.items()
        if notification_id == notification.id
    }
    assert stored["in_app"] == ("sent", None)
    assert stored["email"] == ("failed", "no_destination")
    assert stored["telegram"] == ("failed", "no_destination")


def _price_notification() -> Notification:
    return Notification(
        uuid4(),
        "price_changes",
        {
            "symbol": "AAPL",
            "comparator": "above",
            "threshold": "200.00",
            "observed_price": "200.15",
        },
        NOW,
    )


async def test_brevo_sends_the_rendered_subject_text_and_html() -> None:
    captured: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(200, json={"messageId": "1"})

    client = httpx.AsyncClient(
        base_url="https://api.brevo.com", transport=httpx.MockTransport(handler)
    )
    sender = BrevoEmailSender("key", "from@example.test", client=client)
    recipient = Recipient(uuid4(), frozenset({"email"}), email="to@example.test")

    await sender.send(recipient, _price_notification())

    assert captured["subject"] == "AAPL alcanzó tu objetivo de 200.00 USD"
    assert "AAPL cotiza en 200.15 USD" in str(captured["textContent"])
    assert f"Abrir Acciones UD: {DEFAULT_FRONTEND_URL}/dashboard" in str(
        captured["textContent"]
    )
    assert "<html" in str(captured["htmlContent"])
    assert "AAPL cotiza en 200.15 USD" in str(captured["htmlContent"])
    assert f'href="{DEFAULT_FRONTEND_URL}/dashboard"' in str(
        captured["htmlContent"]
    )


async def test_smtp_sends_the_rendered_subject_with_text_and_html(monkeypatch) -> None:
    captured: dict[str, object] = {}

    async def fake_send(message, **kwargs):
        captured["message"] = message

    monkeypatch.setattr(aiosmtplib, "send", fake_send)
    sender = SmtpEmailSender("smtp.example.test", 587, None, None, "from@example.test")
    recipient = Recipient(uuid4(), frozenset({"email"}), email="to@example.test")

    await sender.send(recipient, _price_notification())

    message = captured["message"]
    assert message["Subject"] == "AAPL alcanzó tu objetivo de 200.00 USD"
    body = message.get_body(preferencelist=("plain",)).get_content()
    assert "AAPL cotiza en 200.15 USD" in body
    assert f"Abrir Acciones UD: {DEFAULT_FRONTEND_URL}/dashboard" in body
    html = message.get_body(preferencelist=("html",)).get_content()
    assert "<html" in html
    assert f'href="{DEFAULT_FRONTEND_URL}/dashboard"' in html


async def test_telegram_sends_the_rendered_html_message() -> None:
    captured: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(200, json={"ok": True})

    client = httpx.AsyncClient(
        base_url="https://api.telegram.org", transport=httpx.MockTransport(handler)
    )
    sender = TelegramBotSender("123:abc", client=client)
    recipient = Recipient(uuid4(), frozenset({"telegram"}), telegram_chat_id="42")

    await sender.send(recipient, _price_notification())

    assert captured["parse_mode"] == "HTML"
    assert captured["chat_id"] == "42"
    assert "<b>Alerta de precio: AAPL</b>" in str(captured["text"])
    assert f'<a href="{DEFAULT_FRONTEND_URL}/dashboard">' in str(captured["text"])
