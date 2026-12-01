from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, Request

from acciones_ud.identity.adapters.inbound.http.deps import require_permission
from acciones_ud.identity.adapters.inbound.http.schemas.admin import (
    AssignmentIn,
    AuditLogPageOut,
    AuditLogQueryIn,
    BrokerActivationOut,
    CreateAssignmentIn,
    PermissionIn,
    PermissionOut,
    PremiumIn,
    PremiumOut,
    RoleAssignmentOut,
    RoleOut,
    StaffCreateIn,
    StaffRegistrationOut,
    UserDirectoryEntryOut,
    UserDirectoryPageOut,
    UserDirectoryQueryIn,
)
from acciones_ud.identity.adapters.inbound.http.schemas.auth import RegisterBaseIn, RegistrationOut
from acciones_ud.identity.adapters.inbound.http.schemas.kyc import KycReconcileIn, KycReconcileOut
from acciones_ud.identity.domain.auth_ports import Record
from acciones_ud.identity.domain.directory import DirectoryEntry
from acciones_ud.identity.domain.models import CurrentUser
from acciones_ud.shared.domain.errors import AppError, ErrorCode
from acciones_ud.shared.infrastructure.http_errors import error_responses

router = APIRouter(prefix="/admin", tags=["identity administration"])
RbacUser = Annotated[CurrentUser, Depends(require_permission("admin:rbac"))]
AdminUser = Annotated[CurrentUser, Depends(require_permission("admin:users"))]
DirectoryReader = Annotated[CurrentUser, Depends(require_permission("admin:users:read"))]
AuditLogReader = Annotated[CurrentUser, Depends(require_permission("admin:audit:log"))]


@router.post(
    "/users/administrators",
    status_code=201,
    response_model=RegistrationOut,
    responses=error_responses(401, 403, 409, 422, 503),
)
async def create_administrator(
    body: RegisterBaseIn,
    request: Request,
    user: Annotated[CurrentUser, Depends(require_permission("admin:users"))],
) -> dict[str, object]:
    from acciones_ud.identity.composition import registration_service

    if "administrator" not in user.roles:
        raise AppError(403, ErrorCode.FORBIDDEN, "Administrator role required.")
    return await registration_service(request).create_administrator(body.model_dump(), user.user_id)


@router.post(
    "/users/staff",
    status_code=201,
    response_model=StaffRegistrationOut,
    responses=error_responses(401, 403, 409, 422, 503),
)
async def create_staff(
    body: StaffCreateIn,
    request: Request,
    user: Annotated[CurrentUser, Depends(require_permission("admin:users"))],
) -> dict[str, object]:
    from acciones_ud.identity.composition import registration_service

    if "administrator" not in user.roles:
        raise AppError(403, ErrorCode.FORBIDDEN, "Administrator role required.")
    payload = body.model_dump()
    role = str(payload.pop("role"))
    return await registration_service(request).create_staff(role, payload, user.user_id)


@router.post(
    "/users/{user_id}/broker-activation",
    response_model=BrokerActivationOut,
    responses=error_responses(401, 403, 404, 409, 422, 503),
)
async def activate_broker(user_id: UUID, request: Request, user: AdminUser) -> Record:
    from acciones_ud.identity.composition import broker_activation_service

    if "administrator" not in user.roles:
        raise AppError(403, ErrorCode.FORBIDDEN, "Administrator role required.")
    return await broker_activation_service(request).activate(user.user_id, user_id)


@router.get(
    "/users",
    response_model=UserDirectoryPageOut,
    responses=error_responses(401, 403, 422, 503),
)
async def list_users(
    request: Request,
    user: DirectoryReader,
    query: Annotated[UserDirectoryQueryIn, Query()],
) -> Record:
    from acciones_ud.identity.composition import user_directory_service

    page = await user_directory_service(request).list(query.to_domain())
    return {
        "items": page.items,
        "total": page.total,
        "limit": query.limit,
        "offset": query.offset,
    }


@router.get(
    "/users/{user_id}",
    response_model=UserDirectoryEntryOut,
    responses=error_responses(401, 403, 404, 422, 503),
)
async def get_user(user_id: UUID, request: Request, user: DirectoryReader) -> DirectoryEntry:
    from acciones_ud.identity.composition import user_directory_service

    return await user_directory_service(request).detail(user_id)


@router.post(
    "/kyc/{user_id}/reconcile",
    response_model=KycReconcileOut,
    responses=error_responses(401, 403, 404, 409, 422, 500, 502, 503),
)
async def reconcile_kyc(
    user_id: UUID,
    request: Request,
    user: AdminUser,
    body: Annotated[KycReconcileIn | None, Body()] = None,
) -> Record:
    from acciones_ud.identity.composition import kyc_reconcile_service

    alpaca_account_id = body.alpaca_account_id if body is not None else None
    return await kyc_reconcile_service(request).reconcile(user.user_id, user_id, alpaca_account_id)


@router.put(
    "/users/{user_id}/premium",
    response_model=PremiumOut,
    responses=error_responses(401, 403, 404, 422, 503),
)
async def premium(user_id: UUID, body: PremiumIn, request: Request, user: AdminUser) -> Record:
    from acciones_ud.identity.composition import rbac_service

    return await rbac_service(request).premium(user_id, body.is_premium, user.user_id)


@router.get(
    "/users/{user_id}/roles",
    response_model=list[RoleAssignmentOut],
    responses=error_responses(401, 403, 404, 422, 503),
)
async def assignments(user_id: UUID, request: Request, user: RbacUser) -> list[Record]:
    from acciones_ud.identity.composition import rbac_service

    return await rbac_service(request).assignments(user_id)


@router.post(
    "/users/{user_id}/roles",
    status_code=201,
    response_model=RoleAssignmentOut,
    responses=error_responses(401, 403, 404, 422, 503),
)
async def create_assignment(
    user_id: UUID, body: CreateAssignmentIn, request: Request, user: RbacUser
) -> Record:
    from acciones_ud.identity.composition import rbac_service

    if (
        body.role in {"broker", "administrator", "auditor_analyst", "director"}
        and "administrator" not in user.roles
    ):
        raise AppError(403, ErrorCode.FORBIDDEN, "Administrator role required.")
    return await rbac_service(request).save(
        user_id, body.role, body.valid_from, body.valid_to, None, actor_id=user.user_id
    )


@router.put(
    "/users/{user_id}/roles/{assignment_id}",
    response_model=RoleAssignmentOut,
    responses=error_responses(401, 403, 404, 409, 422, 503),
)
async def update_assignment(
    user_id: UUID, assignment_id: UUID, body: AssignmentIn, request: Request, user: RbacUser
) -> Record:
    from acciones_ud.identity.composition import rbac_service

    return await rbac_service(request).save(
        user_id, None, body.valid_from, body.valid_to, assignment_id, actor_id=user.user_id
    )


@router.post(
    "/users/{user_id}/roles/{assignment_id}/revoke",
    response_model=RoleAssignmentOut,
    responses=error_responses(401, 403, 404, 409, 422, 503),
)
async def revoke_assignment(
    user_id: UUID, assignment_id: UUID, request: Request, user: RbacUser
) -> Record:
    from acciones_ud.identity.composition import rbac_service

    return await rbac_service(request).save(
        user_id, None, None, None, assignment_id, revoke=True, actor_id=user.user_id
    )


@router.get("/roles", response_model=list[RoleOut], responses=error_responses(401, 403, 503))
async def roles(request: Request, user: RbacUser) -> list[Record]:
    from acciones_ud.identity.composition import rbac_service

    return await rbac_service(request).roles()


@router.get(
    "/permissions", response_model=list[PermissionOut], responses=error_responses(401, 403, 503)
)
async def permissions(request: Request, user: RbacUser) -> list[Record]:
    from acciones_ud.identity.composition import rbac_service

    return await rbac_service(request).permissions()


@router.post(
    "/roles/{role}/permissions",
    response_model=RoleOut,
    responses=error_responses(401, 403, 404, 409, 422, 503),
)
async def add_permission(role: str, body: PermissionIn, request: Request, user: RbacUser) -> Record:
    from acciones_ud.identity.composition import rbac_service

    return await rbac_service(request).change_permission(
        role, body.permission_code, False, user.user_id
    )


@router.delete(
    "/roles/{role}/permissions/{permission_code}",
    response_model=RoleOut,
    responses=error_responses(401, 403, 404, 409, 422, 503),
)
async def remove_permission(
    role: str, permission_code: str, request: Request, user: RbacUser
) -> Record:
    from acciones_ud.identity.composition import rbac_service

    return await rbac_service(request).change_permission(role, permission_code, True, user.user_id)


@router.get(
    "/audit-log",
    response_model=AuditLogPageOut,
    responses=error_responses(401, 403, 422, 503),
)
async def audit_log(
    request: Request,
    user: AuditLogReader,
    query: Annotated[AuditLogQueryIn, Query()],
) -> Record:
    from acciones_ud.identity.composition import audit_log_service

    page = await audit_log_service(request).list(query.to_domain())
    return {
        "items": page.items,
        "total": page.total,
        "limit": query.limit,
        "offset": query.offset,
    }
