from fastapi import APIRouter, BackgroundTasks, Request, Response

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
from acciones_ud.identity.adapters.inbound.http.schemas.password import (
    PasswordResetAcceptedOut,
    PasswordResetConfirmIn,
    PasswordResetIn,
)
from acciones_ud.identity.domain.interests import InterestOptions
from acciones_ud.shared.domain.errors import AppError, ErrorCode
from acciones_ud.shared.infrastructure.cookies import clear_auth_cookies, set_auth_cookies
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


@router.post(
    "/password-reset",
    status_code=202,
    response_model=PasswordResetAcceptedOut,
    responses=error_responses(422, 429, 503),
)
async def request_password_reset(
    body: PasswordResetIn, request: Request, background: BackgroundTasks
) -> dict[str, str]:
    from acciones_ud.identity.composition import password_service

    throttle = request.app.state.password_reset_throttle
    key = f"{request.client.host if request.client else 'unknown'}:{body.email.strip().lower()}"
    if not throttle.allow(key):
        raise AppError(
            429,
            ErrorCode.PASSWORD_RESET_THROTTLED,
            "Too many password reset requests.",
        )
    throttle.record_failure(key)
    service = password_service(request)
    delivery = await service.request_reset(
        body.email,
        request.client.host if request.client else "",
        request.headers.get("user-agent", ""),
    )
    if delivery is not None:
        background.add_task(service.deliver, delivery)
    return {"status": "accepted"}


@router.post(
    "/password-reset/confirm",
    status_code=204,
    responses=error_responses(400, 422, 503),
)
async def confirm_password_reset(body: PasswordResetConfirmIn, request: Request) -> Response:
    from acciones_ud.identity.composition import password_service

    await password_service(request).confirm_reset(
        body.token,
        body.new_password,
        request.client.host if request.client else "",
        request.headers.get("user-agent", ""),
    )
    response = Response(status_code=204)
    clear_auth_cookies(response, request.app.state.settings)
    return response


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
