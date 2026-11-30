"""RF-26: read broadcast destinations from the identity user table."""

from uuid import UUID

import sqlalchemy as sa

from acciones_ud.admin.domain.notification_broadcast import BroadcastRecipient


class BroadcastDirectory:
    async def all(self) -> list[BroadcastRecipient]:
        from acciones_ud.shared.infrastructure.db import unit_of_work

        async with unit_of_work() as session:
            rows = await session.execute(
                sa.text("SELECT id,email,telegram_chat_id FROM users ORDER BY created_at,id")
            )
            return [
                BroadcastRecipient(row[0], row[1], row[2])
                for row in rows
            ]

    async def by_id(self, user_id: UUID) -> BroadcastRecipient | None:
        from acciones_ud.shared.infrastructure.db import unit_of_work

        async with unit_of_work() as session:
            row = (
                await session.execute(
                    sa.text(
                        "SELECT id,email,telegram_chat_id FROM users WHERE id = :id"
                    ),
                    {"id": user_id},
                )
            ).first()
            return BroadcastRecipient(row[0], row[1], row[2]) if row is not None else None
