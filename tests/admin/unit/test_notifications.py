from uuid import uuid4

import pytest

from acciones_ud.admin.application.notification_service import NotificationBroadcastService
from acciones_ud.admin.domain.notification_broadcast import (
    BroadcastRecipient,
    DeliveryCount,
)
from acciones_ud.shared.domain.audit_entry import RequestMeta
from acciones_ud.shared.domain.errors import AppError, ErrorCode
from tests.admin.fakes import setup


class Directory:
    def __init__(self, recipients):
        self.recipients, self.by_id_calls = recipients, []

    async def all(self):
        return list(self.recipients)

    async def by_id(self, user_id):
        self.by_id_calls.append(user_id)
        return next((r for r in self.recipients if r.user_id == user_id), None)


class Sender:
    def __init__(self, deliveries):
        self.deliveries, self.calls = deliveries, []

    async def send(self, recipients, channels, payload):
        self.calls.append((recipients, channels, payload))
        return dict(self.deliveries)


async def test_broadcast_to_all_selected_channels_and_audit():
    uow, clock, actor, step = setup()
    recipients = [
        BroadcastRecipient(uuid4(), email="a@test", telegram_chat_id=None),
        BroadcastRecipient(uuid4(), email=None, telegram_chat_id="42"),
    ]
    directory = Directory(recipients)
    sender = Sender(
        {
            "email": DeliveryCount(sent=1, failed=1),
            "in_app": DeliveryCount(sent=2),
        }
    )
    service = NotificationBroadcastService(uow, directory, sender, step, clock)

    result = await service.broadcast(
        None,
        ["in_app", "email"],
        "Mantenimiento",
        "La plataforma estará en mantenimiento.",
        actor,
        "123456",
        RequestMeta(),
    )

    assert result == {
        "target_user_id": None,
        "recipients": 2,
        "channels": ["email", "in_app"],
        "deliveries": {
            "email": {"sent": 1, "failed": 1, "pending": 0},
            "in_app": {"sent": 2, "failed": 0, "pending": 0},
        },
    }
    assert sender.calls[0][0] == recipients
    assert sender.calls[0][1] == ("email", "in_app")
    assert sender.calls[0][2] == {
        "title": "Mantenimiento",
        "message": "La plataforma estará en mantenimiento.",
    }
    record = uow.work.audit.rows[-1]
    assert record.action == "admin_notification_sent"
    assert record.target_type == "notification" and record.target_id == "all"
    assert record.actor_user_id == actor
    assert record.payload["recipients"] == 2
    assert record.payload["deliveries"]["email"] == {
        "sent": 1,
        "failed": 1,
        "pending": 0,
    }


async def test_broadcast_to_one_user_and_missing_user():
    uow, clock, actor, step = setup()
    recipient = BroadcastRecipient(uuid4(), email="a@test")
    directory = Directory([recipient])
    sender = Sender({"in_app": DeliveryCount(sent=1)})
    service = NotificationBroadcastService(uow, directory, sender, step, clock)

    result = await service.broadcast(
        recipient.user_id,
        ["in_app"],
        "Hola",
        "Mensaje",
        actor,
        "123456",
        RequestMeta(),
    )

    assert result["target_user_id"] == recipient.user_id
    assert result["recipients"] == 1
    assert directory.by_id_calls == [recipient.user_id]
    assert uow.work.audit.rows[-1].target_id == str(recipient.user_id)

    with pytest.raises(AppError) as caught:
        await service.broadcast(
            uuid4(), ["in_app"], "Hola", "Mensaje", actor, "123456", RequestMeta()
        )
    assert caught.value.status == 404
    assert caught.value.code == ErrorCode.NOT_FOUND


async def test_broadcast_rejects_empty_or_unknown_channels():
    uow, clock, actor, step = setup()
    service = NotificationBroadcastService(uow, Directory([]), Sender({}), step, clock)
    for channels in ([], ["push"]):
        with pytest.raises(AppError) as caught:
            await service.broadcast(
                None, channels, "Hola", "Mensaje", actor, "123456", RequestMeta()
            )
        assert caught.value.status == 422
        assert caught.value.code == ErrorCode.VALIDATION_ERROR
