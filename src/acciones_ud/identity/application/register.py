from typing import cast
from uuid import UUID

from acciones_ud.identity.domain.audit import AuditAction, build_entry
from acciones_ud.identity.domain.auth_ports import TotpProvider
from acciones_ud.identity.domain.interests import normalize_interests
from acciones_ud.identity.domain.ports import PasswordHasher, SecretCipher, UnitOfWorkFactory
from acciones_ud.identity.domain.registration import STAFF_KINDS, build_new_user
from acciones_ud.shared.domain.clock import Clock


class RegistrationService:
    def __init__(
        self,
        uow: UnitOfWorkFactory,
        hasher: PasswordHasher,
        clock: Clock,
        cipher: SecretCipher | None = None,
        totp: TotpProvider | None = None,
    ) -> None:
        self.uow, self.hasher, self.clock = uow, hasher, clock
        self.cipher, self.totp = cipher, totp

    async def register(
        self,
        kind: str,
        payload: dict[str, object],
        actor_id: UUID | None = None,
        *,
        totp_secret_enc: str | None = None,
        audit: tuple[AuditAction, dict[str, object]] | None = None,
    ) -> dict[str, object]:
        user, role = build_new_user(kind, payload, totp_secret_enc=totp_secret_enc)
        user["password_hash"] = self.hasher.hash(str(payload["password"]))
        user["terms_accepted_at"] = self.clock.now()
        async with self.uow() as work:
            if user["interests"]:
                user["interests"] = normalize_interests(
                    cast(list[str], user["interests"]), await work.interests.known_interests()
                )
            user_id = await work.users.insert(user, role)
            if actor_id is not None:
                if audit is None and kind == "administrator":
                    audit = (AuditAction.ADMINISTRATOR_CREATED, {})
                if audit is not None:
                    action, entry_payload = audit
                    await work.audit.append(
                        build_entry(
                            action,
                            actor_id,
                            "user",
                            str(user_id),
                            entry_payload,
                            self.clock.now(),
                        )
                    )
        return {"user_id": user_id, "account_status": user["account_status"]}

    async def register_investor(self, payload: dict[str, object]) -> dict[str, object]:
        return await self.register("investor", payload)

    async def register_broker(self, payload: dict[str, object]) -> dict[str, object]:
        return await self.register("broker", payload)

    async def create_administrator(
        self, payload: dict[str, object], actor_id: UUID | None = None
    ) -> dict[str, object]:
        return await self.register("administrator", payload, actor_id)

    async def create_staff(
        self, kind: str, payload: dict[str, object], actor_id: UUID
    ) -> dict[str, object]:
        if kind not in STAFF_KINDS:
            raise ValueError("Unknown staff kind")
        if self.cipher is None or self.totp is None:
            raise RuntimeError("Staff creation requires TOTP provisioning")
        secret = self.totp.new_secret()
        result = await self.register(
            kind,
            payload,
            actor_id,
            totp_secret_enc=self.cipher.encrypt(secret),
            audit=(AuditAction.STAFF_ACCOUNT_CREATED, {"role": kind}),
        )
        return {
            **result,
            "role": kind,
            "totp_secret": secret,
            "otpauth_uri": self.totp.uri(secret, str(payload["email"]).strip()),
        }
