"""RF-02: password recovery and authenticated password change."""

import logging
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlencode
from uuid import UUID

from acciones_ud.identity.domain.auth_ports import (
    AuthWorkFactory,
    PasswordResetNotifier,
    TokenGenerator,
)
from acciones_ud.identity.domain.password_reset import usable
from acciones_ud.identity.domain.ports import PasswordHasher
from acciones_ud.identity.domain.validation import normalize_email, valid_password
from acciones_ud.shared.domain.clock import Clock
from acciones_ud.shared.domain.errors import AppError, ErrorCode

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResetDelivery:
    email: str
    link: str


class PasswordService:
    def __init__(
        self,
        uow: AuthWorkFactory,
        hasher: PasswordHasher,
        tokens: TokenGenerator,
        clock: Clock,
        notifier: PasswordResetNotifier,
        ttl_seconds: int,
        frontend_url: str,
        reset_path: str,
    ) -> None:
        self.uow, self.hasher, self.tokens = uow, hasher, tokens
        self.clock, self.notifier = clock, notifier
        self.ttl_seconds, self.frontend_url, self.reset_path = (
            ttl_seconds,
            frontend_url,
            reset_path,
        )

    async def request_reset(self, email: str, ip: str, agent: str) -> ResetDelivery | None:
        """Return a delivery only for a registered email; the caller stays generic."""
        now = self.clock.now()
        user = None
        async with self.uow() as work:
            repo = work.auth
            user = await repo.find_user(normalize_email(email))
            if user is None:
                await repo.audit(None, "password_reset", "unknown_email", None, ip, agent)
                return None
            token = self.tokens.new()
            expires = now + timedelta(seconds=self.ttl_seconds)
            await repo.replace_reset_token(user["id"], self.tokens.digest(token), now, expires)
            await repo.audit(user["id"], "password_reset", "requested", None, ip, agent)
        link = (
            f"{self.frontend_url.rstrip('/')}{self.reset_path}"
            f"?{urlencode({'token': token})}"
        )
        return ResetDelivery(str(user["email"]), link)

    async def deliver(self, delivery: ResetDelivery) -> None:
        try:
            await self.notifier.send(delivery.email, delivery.link)
        except Exception as exc:
            logger.warning("password reset email delivery failed: %s", type(exc).__name__)

    async def confirm_reset(self, token: str, new_password: str, ip: str, agent: str) -> None:
        if not valid_password(new_password):
            raise AppError(422, ErrorCode.VALIDATION_ERROR, "Invalid field: new_password")
        now = self.clock.now()
        digest = self.tokens.digest(token)
        failure: AppError | None = None
        async with self.uow() as work:
            repo = work.auth
            record = await repo.lock_reset_token(digest)
            if record is None or not usable(
                record["expires_at"], record["used_at"], record["invalidated_at"], now
            ):
                await repo.audit(
                    record["user_id"] if record else None,
                    "password_reset",
                    "invalid_token",
                    None,
                    ip,
                    agent,
                )
                failure = AppError(
                    400, ErrorCode.PASSWORD_RESET_INVALID, "Invalid or expired reset token."
                )
            elif not await repo.consume_reset_token(record["id"], now):
                await repo.audit(
                    record["user_id"], "password_reset", "invalid_token", None, ip, agent
                )
                failure = AppError(
                    400, ErrorCode.PASSWORD_RESET_INVALID, "Invalid or expired reset token."
                )
            else:
                await repo.update_user(
                    record["user_id"],
                    {"password_hash": self.hasher.hash(new_password), "updated_at": now},
                )
                await repo.invalidate_reset_tokens(record["user_id"], now)
                await repo.revoke_all(record["user_id"], now)
                await repo.audit(
                    record["user_id"], "password_reset", "success", None, ip, agent
                )
        if failure is not None:
            raise failure

    async def change_password(
        self,
        user_id: UUID,
        current_password: str,
        new_password: str,
        ip: str,
        agent: str,
    ) -> None:
        if not valid_password(new_password):
            raise AppError(422, ErrorCode.VALIDATION_ERROR, "Invalid field: new_password")
        now = self.clock.now()
        failure: AppError | None = None
        async with self.uow() as work:
            repo = work.auth
            user = await repo.lock_user(user_id)
            if not self.hasher.verify(current_password, user["password_hash"]):
                await repo.audit(user_id, "password_change", "wrong_password", None, ip, agent)
                failure = AppError(
                    400,
                    ErrorCode.INVALID_CURRENT_PASSWORD,
                    "Current password is invalid.",
                )
            else:
                await repo.update_user(
                    user_id,
                    {"password_hash": self.hasher.hash(new_password), "updated_at": now},
                )
                await repo.invalidate_reset_tokens(user_id, now)
                await repo.revoke_all(user_id, now)
                await repo.audit(user_id, "password_change", "success", None, ip, agent)
        if failure is not None:
            raise failure
