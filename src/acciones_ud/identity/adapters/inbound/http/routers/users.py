from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from acciones_ud.identity.adapters.inbound.http.deps import get_current_user, require_permission
from acciones_ud.identity.adapters.inbound.http.schemas.password import PasswordChangeIn
from acciones_ud.identity.adapters.inbound.http.schemas.preferences import InterestsIn
from acciones_ud.identity.adapters.inbound.http.schemas.users import (
    PersonalProfileOut,
    ProfilePatchIn,
    UserMeOut,
)
from acciones_ud.identity.domain.auth_ports import Record
from acciones_ud.identity.domain.models import CurrentUser
from acciones_ud.shared.infrastructure.cookies import clear_auth_cookies
from acciones_ud.shared.infrastructure.http_errors import error_responses

router = APIRouter(prefix="/users/me", tags=["account"])


@router.get("", response_model=UserMeOut, responses=error_responses(401, 503))
async def me(request: Request, user: Annotated[CurrentUser, Depends(get_current_user)]) -> Record:
    from acciones_ud.identity.composition import account_info_service

    return await account_info_service(request).me(user)


@router.patch(
    "",
    response_model=PersonalProfileOut,
    responses=error_responses(401, 409, 422, 503),
    description=(
        "Update only supplied personal fields. Null, empty and unknown fields are rejected. "
        "Requires an authenticated user with no KYC reservation or account; otherwise "
        "409 PROFILE_KYC_LOCKED. Does not update Alpaca."
    ),
)
async def update_profile(
    body: ProfilePatchIn,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> Record:
    from acciones_ud.identity.composition import account_service

    return await account_service(request).update_profile(
        user.user_id, body.model_dump(exclude_unset=True)
    )


@router.post("/password", status_code=204, responses=error_responses(400, 401, 422, 503))
async def change_password(
    body: PasswordChangeIn,
    request: Request,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> Response:
    from acciones_ud.identity.composition import password_service

    await password_service(request).change_password(
        user.user_id,
        body.current_password,
        body.new_password,
        request.client.host if request.client else "",
        request.headers.get("user-agent", ""),
    )
    response = Response(status_code=204)
    clear_auth_cookies(response, request.app.state.settings)
    return response


@router.post("/mfa/recovery-codes", responses=error_responses(401, 409, 503))
async def regenerate_codes(
    request: Request, user: Annotated[CurrentUser, Depends(get_current_user)]
) -> dict[str, list[str]]:
    from acciones_ud.identity.composition import auth_service

    return {"recovery_codes": await auth_service(request).regenerate(user.user_id)}


@router.put("/interests", response_model=InterestsIn, responses=error_responses(401, 403, 422, 503))
async def interests(
    body: InterestsIn,
    request: Request,
    user: Annotated[CurrentUser, Depends(require_permission("account:manage"))],
) -> Record:
    from acciones_ud.identity.composition import account_service

    return await account_service(request).interests(user.user_id, body.interests, body.level)
