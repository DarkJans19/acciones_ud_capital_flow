from datetime import UTC, datetime

import pytest
import sqlalchemy as sa

from acciones_ud.market_data.adapters.outbound.persistence.notification_repository import (
    NotificationRepository,
)


@pytest.mark.db
async def test_in_app_listing_requires_an_in_app_delivery_and_summarizes(db_session):
    user = (await db_session.execute(sa.text("SELECT id FROM users LIMIT 1"))).scalar_one()
    repository = NotificationRepository(db_session)
    now = datetime.now(UTC)
    visible = await repository.create(user, "price_changes", {"symbol": "AAPL"}, now)
    await repository.add_delivery(visible.id, "in_app", "sent")
    hidden = await repository.create(user, "admin_announcement", {"title": "Aviso"}, now)
    await repository.add_delivery(hidden.id, "email", "failed")

    listed = await repository.list_in_app(user, 10)
    assert [notification.id for notification in listed] == [visible.id]

    summary = await repository.delivery_summary([visible.id, hidden.id])
    assert summary == {"in_app": {"sent": 1}, "email": {"failed": 1}}
