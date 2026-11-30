from fastapi import APIRouter, Request, Response

from acciones_ud.identity.adapters.inbound.http.schemas.auth import (
    InterestOptionsOut,
    LoginIn,
    LoginOut,
    MfaVerifyIn,
    MfaVerifyOut,
    RegisterBrokerIn,
    RegisterInvestorIn,
    RegistrationOut,
)
from acciones_ud.identity.domain.interests import InterestOptions
from acciones_ud.shared.domain.errors import AppError, ErrorCode
from acciones_ud.shared.infrastructure.cookies import set_auth_cookies
from acciones_ud.shared.infrastructure.http_errors import error_responses

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.get("/interest-options", response_model=InterestOptionsOut, responses=error_responses(503))
async def interest_options(request: Request) -> InterestOptions:
    from acciones_ud.identity.composition import account_service

    return await account_service(request).interest_options()


@router.post(
    "/register",
    status_code=201,
    response_model=RegistrationOut,
    responses=error_responses(409, 422, 503),
)
async def register_investor(body: RegisterInvestorIn, request: Request) -> dict[str, object]:
    from acciones_ud.identity.composition import registration_service

    return await registration_service(request).register_investor(body.model_dump())


@router.post(
    "/register/broker",
    status_code=201,
    response_model=RegistrationOut,
    responses=error_responses(409, 422, 503),
)
async def register_broker(body: RegisterBrokerIn, request: Request) -> dict[str, object]:
    from acciones_ud.identity.composition import registration_service

    return await registration_service(request).register_broker(body.model_dump())


@router.post("/login", response_model=LoginOut, responses=error_responses(401, 422, 429, 503))
async def login(body: LoginIn, request: Request) -> dict[str, object]:
    from acciones_ud.identity.composition import auth_service

    throttle = request.app.state.login_throttle
    key = f"{request.client.host if request.client else 'unknown'}:{body.email.strip().lower()}"
    if not throttle.allow(key):
        raise AppError(429, ErrorCode.LOGIN_THROTTLED, "Too many login attempts.")
    try:
        result = await auth_service(request).login(
            body.email,
            body.password,
            request.client.host if request.client else "",
            request.headers.get("user-agent", ""),
        )
    except AppError as exc:
        if exc.status == 401:
            throttle.record_failure(key)
        raise
    throttle.reset(key)
    return result


@router.post("/mfa/verify", response_model=MfaVerifyOut, responses=error_responses(401, 422, 503))
async def verify_mfa(body: MfaVerifyIn, request: Request, response: Response) -> dict[str, object]:
    from acciones_ud.identity.composition import auth_service

    result = await auth_service(request).verify(
        body.mfa_token,
        body.code,
        body.recovery_code,
        request.client.host if request.client else "",
        request.headers.get("user-agent", ""),
    )
    set_auth_cookies(
        response, result.pop("access"), result.pop("refresh"), request.app.state.settings
    )
    return result
