# Feature: Password recovery and password change

Objective: let an unauthenticated user reset a forgotten password through a single-use email link, and let an authenticated user change the password from the profile section; both flows revoke every session and clear auth cookies.
Branch: `feat/password-recovery` (backend) and `feat/password-recovery` (frontend). Delivery: work-unit commits. Test runners: `uv run pytest` (DB tests require `TEST_DATABASE_URL`) and `npm run check` in `../front-acccionesUD`.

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
- **F1** The login screen links to `/recuperar-contrasena` with the text `¿Olvidaste tu contraseña?`.
- **F2** `/recuperar-contrasena` validates the email locally, posts to `POST /api/v1/auth/password-reset` through `browserHttp`, and always shows the generic message `Si existe una cuenta con ese correo, enviamos un enlace para restablecer la contraseña.`; `429` shows a wait message and the endpoint's existence is never disclosed.
- **F3** `/reset-password?token=<opaque>` reads the token from `searchParams`, shows an invalid-link message when it is missing, validates the new password (8-128 characters, at least one letter and one digit) and its confirmation, posts to `POST /api/v1/auth/password-reset/confirm`, and on `204` shows the success state with a link to `/login`; `400 PASSWORD_RESET_INVALID` shows `El enlace no es válido o venció. Solicita uno nuevo.`
- **F4** The profile section renders a change-password form with current, new and confirmation fields; it validates locally, posts to `POST /api/v1/users/me/password`, shows `La contraseña actual no es correcta.` for `400 INVALID_CURRENT_PASSWORD`, and on `204` closes the local session and redirects to `/login` without showing the old session again.
- **F5** The form is reachable from both the full dashboard profile dialog (`Datos & Seguridad`) and the pending-broker account panel; all text is bilingual through `useLocale().tx`, styles use CSS modules and design tokens, and no `fetch` or `process.env` is used outside the approved modules.
- **F6** Vitest covers the login link, the request page, the reset page (missing token, mismatch, success and invalid token) and the change-password form (wrong current, success callback); `npm run check` and `npm run build` pass in `../front-acccionesUD`.

## Tasks

- T1 (S1-S3, S7-S8) domain rules and ports, migration `0014`, table metadata, repository operations, email sender, request/confirm/change service; route: inline; status: done; evidence: `uv run mypy src` clean.
- T2 (S4-S5) HTTP schemas, routers, cookie clearing, reset throttle and composition wiring; route: inline; status: done; evidence: OpenAPI contract tests pass.
- T3 (S6, S9) unit and DB-backed tests, fake repository updates, spec documentation and full checks; route: inline; status: partial; evidence: focused 320 passed, 24 skipped; DB tests written but skipped because `TEST_DATABASE_URL` is unset. Native review blocked by an OpenCode provider failure.
- FT1 (F1, F5) login link, API client functions and bilingual labels; route: inline; status: done; evidence: `src/features/login/password-api.ts`, `LoginForm.tsx`, `login.module.css`.
- FT2 (F2, F3) `/recuperar-contrasena` and `/reset-password` pages with their tests; route: inline; status: done; evidence: routes in `next build`, 7 focused tests.
- FT3 (F4, F5) change-password form in the profile dialog and pending-broker panel, with cache clear and redirect; route: inline; status: done; evidence: `ChangePasswordForm.tsx` wired to `onLogout`, 3 focused tests.
- FT4 (F6) Vitest, `npm run check` and `npm run build`; route: inline; status: done; evidence: `npm run check` -> 84 files, 418 tests passed; `npm run build` -> `/recuperar-contrasena` and `/reset-password` emitted.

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
- R1: native review `review-100457b991391447` started for both commits (22 files, 1162 lines). Despite an immediate relay refusal, all four lens children completed and their results were captured (`risk`, `resilience`, `readability`, `reliability`). The refuter completed and corroborated `R1-001` (reset timing enumeration) and `R3-reset-token-race`; Go refused to capture the refuter for OpenCode with `provider runtime "opencode" has no Go-owned role capture contract`, so the review remains in `reviewing` with no receipt. The authority was not abandoned.
- P1: frontend integration is implemented in the sibling `../front-acccionesUD` repository: `/recuperar-contrasena`, `/reset-password`, the login link and the profile change-password form. The frontend `contracts/openapi.json` and generated types remain stale and are not used by the new calls.
- L2 (user, verbatim): "No hagas correcciones, lo importante es que sirva, que falta del front??"
- V6: frontend `npm run check` -> Prettier, ESLint, strict TypeScript, boundaries, OpenAPI consistency and Vitest (84 files, 418 tests) passed. `.atl/` was added to `.prettierignore` because it is an untracked local agent directory.
- V7: frontend `npm run build` passed; the route table includes `/recuperar-contrasena` (static) and `/reset-password` (dynamic). The frontend OpenAPI contract remains stale but the new calls are hand-written Zod contracts through `browserHttp`.
