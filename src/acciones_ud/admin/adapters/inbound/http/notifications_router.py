"""RF-26: administrative notification broadcast endpoint."""

from fastapi import APIRouter, Request

from acciones_ud.admin.adapters.inbound.http import schemas as s
from acciones_ud.admin.adapters.inbound.http.deps import AuditRoute, NotificationsAdmin
from acciones_ud.shared.infrastructure.http_errors import error_responses
from acciones_ud.shared.infrastructure.request_meta import request_meta

router = APIRouter(
    prefix="/admin/notifications",
    tags=["admin-notifications"],
    route_class=AuditRoute,
    responses=error_responses(401, 403, 404, 409, 422, 503),
)


@router.post("", response_model=s.AdminNotificationOut)
async def send(
    body: s.AdminNotificationIn,
    request: Request,
    user: NotificationsAdmin,
) -> object:
    return await request.app.state.admin_notifications.broadcast(
        body.user_id,
        body.channels,
        body.title,
        body.message,
        user.user_id,
        body.totp_code,
        request_meta(request),
    )
