# Feature: Password recovery and password change

Objective: let an unauthenticated user reset a forgotten password through a single-use email link, and let an authenticated user change the password from the profile section; both flows revoke every session and clear auth cookies.
Branch: `main`. Delivery: work-unit commits. Test runner: `uv run pytest` (DB tests require `TEST_DATABASE_URL`).

## Specs

- **S1** `POST /api/v1/auth/password-reset` accepts `email`, returns `202 {"status":"accepted"}` for every well-formed email whether or not an account exists, and sends a link only when the account exists; the response never reveals account existence.
- **S2** The link points to `{frontend_url}{password_reset_path}?token=<opaque>`; the token is 30 minutes by default, single use, stored only as a SHA-256 digest, and bound to the user that requested it.
- **S3** A new request invalidates previous unused tokens for that user; requests are limited per client IP and email and return `429 PASSWORD_RESET_THROTTLED` when the budget is exhausted.
- **S4** `POST /api/v1/auth/password-reset/confirm` accepts `token`, `new_password` and `confirm_password`; the schema enforces the registration password policy (8-128 characters, at least one letter and one digit) and equality of the two passwords with `422 VALIDATION_ERROR`; a valid token changes only that account's password, consumes the token, invalidates the rest, revokes every session and clears auth cookies with `204`.
- **S5** `POST /api/v1/users/me/password` requires an authenticated session and accepts `current_password`, `new_password` and `confirm_password`; a wrong current password returns `400 INVALID_CURRENT_PASSWORD` without changes; success returns `204`, revokes every session, invalidates pending reset tokens and clears auth cookies.
- **S6** Neither flow changes TOTP enrollment, recovery codes, roles, KYC data or any account other than the authenticated user or the token owner.
- **S7** Both flows append `auth_events` rows without tokens or passwords; migration `0014` creates `password_reset_tokens` with RLS and extends the `auth_events` kind/result checks.
- **S8** Email delivery uses Brevo when `BREVO_API_KEY` is set, SMTP when `SMTP_HOST` is set, and otherwise logs; the link itself is logged only outside production.
- **S9** `uv run ruff check .`, `uv run mypy src` and the focused tests pass; DB tests run when `TEST_DATABASE_URL` is set.

## Tasks

- T1 (S1-S3, S7-S8) domain rules and ports, migration `0014`, table metadata, repository operations, email sender, request/confirm/change service; route: inline; status: done; evidence: `uv run mypy src` clean.
- T2 (S4-S5) HTTP schemas, routers, cookie clearing, reset throttle and composition wiring; route: inline; status: done; evidence: OpenAPI contract tests pass.
- T3 (S6, S9) unit and DB-backed tests, fake repository updates, spec documentation and full checks; route: inline; status: partial; evidence: focused 320 passed, 24 skipped; DB tests written but skipped because `TEST_DATABASE_URL` is unset. Native review blocked by an OpenCode provider failure.

## Log

- L1 (user, verbatim): "Quiero agregar una parte de recuperar contraseña y cambiar contraseña, recuperar contraseña será en el login en caso de que al usuario se le olvide, se le enviará un link al correo que suministre que lo dirigirá al endpoint de cambiar contraseña, solo se puede cambiar si se accede a ese link y solo afecta a la cuenta de ese correo, la parte de cambiar contraseña será en el la sección perfíl, donde ingresará la contraseña actual y la nueva, y la confirmará ingresandola nuevamente, al darle al botón para confirmar el cambio se le cerrará la sesión y se le redigirá al login para que inicie sesión con la nueva contraseña, antes de tocar código dime el plan, que cambios harás, si se romperá algo, y el paso a paso que harás para ejecutar"
- D1 (user): the email link points to the frontend route, not to a backend HTML page.
- D2: reset does not clear TOTP or recovery codes; email possession alone must not remove the second factor.
- D3: both flows revoke every session, not only the current one, and the frontend redirects to login after the `204`.
- V1: `uv run ruff check .` and `uv run mypy src` pass (410 source files).
- V2: `uv run pytest -q` -> 845 passed, 52 skipped, 3 failed in the first run; the three were the OpenAPI public-route contracts, updated to list both reset endpoints. Focused rerun: 19 passed.
- V3: `tests/identity/test_password_recovery.py` -> 9 passed.
- V4: `tests/identity/test_password_recovery_postgres.py` -> 3 skipped because `TEST_DATABASE_URL` is unset; migration `0014` and DB behavior remain unverified in this environment.
- V5: `uv run pytest tests/identity tests/security -q` -> 320 passed, 24 skipped after the OpenAPI public-route updates.
- C1: commit `98b5d6a` stores and delivers single-use reset tokens; commit `dce2f98` exposes the reset and change endpoints with tests and spec updates.
- R1: native review `review-100457b991391447` started for both commits (22 files, 1162 lines). All four lens Tasks were refused with `opencode_review_transport_relay_refused (reason: provider_failed)` before reviewer dispatch; STATUS re-offers the same slots. The review authority remains open and no receipt exists. This matches known Gentle AI/OpenCode provider-failure reports (#5687, #4471) and was not worked around.
- P1: frontend integration remains out of this repository: the `/reset-password` route, the profile password form and the post-204 redirect must consume the two new endpoints. The frontend `contracts/openapi.json` and generated types are now stale.
