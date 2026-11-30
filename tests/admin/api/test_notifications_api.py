from uuid import uuid4

from fastapi.testclient import TestClient

from acciones_ud.admin.application.notification_service import NotificationBroadcastService
from acciones_ud.admin.domain.notification_broadcast import (
    BroadcastRecipient,
    DeliveryCount,
)
from acciones_ud.identity.adapters.inbound.http.deps import get_current_user
from acciones_ud.identity.domain.models import CurrentUser
from acciones_ud.main import create_app
from tests.admin.fakes import setup


class Directory:
    async def all(self):
        return [BroadcastRecipient(uuid4(), email="a@test")]

    async def by_id(self, user_id):
        return BroadcastRecipient(user_id, email="a@test")


class Sender:
    def __init__(self):
        self.calls = []

    async def send(self, recipients, channels, payload):
        self.calls.append((recipients, channels, payload))
        return {"in_app": DeliveryCount(sent=len(recipients))}


def _principal(roles, permissions):
    return CurrentUser(
        uuid4(),
        uuid4(),
        "admin@test",
        "active",
        False,
        frozenset(roles),
        frozenset(permissions),
    )


def _app(api_settings, principal):
    app = create_app(api_settings)
    uow, clock, actor, step = setup()
    sender = Sender()
    app.state.admin_notifications = NotificationBroadcastService(
        uow, Directory(), sender, step, clock
    )
    app.dependency_overrides[get_current_user] = lambda: principal
    return app, sender


def test_admin_notification_endpoint_broadcasts_and_returns_delivery_counts(api_settings):
    app, sender = _app(
        api_settings, _principal({"administrator"}, {"admin:users"})
    )
    response = TestClient(app).post(
        "/api/v1/admin/notifications",
        json={
            "title": "  Mantenimiento  ",
            "message": "  La plataforma estará en mantenimiento.  ",
            "channels": ["in_app"],
            "totp_code": "123456",
        },
    )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "target_user_id": None,
        "recipients": 1,
        "channels": ["in_app"],
        "deliveries": {
            "in_app": {"sent": 1, "failed": 0, "pending": 0},
        },
    }
    assert sender.calls[0][2] == {
        "title": "Mantenimiento",
        "message": "La plataforma estará en mantenimiento.",
    }


def test_admin_notification_endpoint_rejects_invalid_channels_and_roles(api_settings):
    app, sender = _app(api_settings, _principal({"administrator"}, {"admin:users"}))
    client = TestClient(app)
    response = client.post(
        "/api/v1/admin/notifications",
        json={
            "title": "Aviso",
            "message": "Mensaje",
            "channels": ["in_app", "in_app"],
            "totp_code": "123456",
        },
    )
    assert response.status_code == 422
    assert sender.calls == []

    app, sender = _app(api_settings, _principal({"investor"}, set()))
    response = TestClient(app).post(
        "/api/v1/admin/notifications",
        json={
            "title": "Aviso",
            "message": "Mensaje",
            "channels": ["in_app"],
            "totp_code": "123456",
        },
    )
    assert response.status_code == 403
    assert sender.calls == []
