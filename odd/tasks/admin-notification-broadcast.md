# Feature: Administrative notification broadcast

Objective: let an administrator send one announcement to one user or every user through any combination of `in_app`, `email`, `sms` and `telegram`, and expose the composer in the admin panel.
Branch: `main`. Delivery: uncommitted work units across the backend and `../front-acccionesUD`. Test runner: `uv run pytest`; frontend: `npm test`.

## Specs

- **S1** `POST /api/v1/admin/notifications` accepts `title` 1-120 characters, `message` 1-2000 characters, `channels` with 1-4 unique values from `in_app`, `email`, `sms`, `telegram`, optional `user_id` (null or absent means every user), and `totp_code`.
- **S2** The endpoint requires an active session with permission `admin:users` and the `administrator` role; unauthenticated is 401, missing permission/role is 403, both before body validation.
- **S3** The endpoint requires TOTP step-up with the same 409/401 codes used by the other administrative mutations.
- **S4** `user_id` present selects only that user and returns 404 `NOT_FOUND` when it does not exist; `user_id` null selects every row in `users`.
- **S5** One stored notification and one delivery row per selected channel are created per recipient with event type `admin_announcement`; the existing `Notifier` dispatch marks `sent`, `failed` or `pending` without aborting the request.
- **S6** The response contains `target_user_id`, `recipients`, `channels` and per-channel `sent`/`failed`/`pending` counts.
- **S7** The action is appended to `admin_audit_log` with action `admin_notification_sent` and allowlisted payload `title`, `channels`, `target_user_id`, `recipients`, `deliveries`.
- **S8** `GET /api/v1/notifications` only returns notifications that have an `in_app` delivery, so an email-only broadcast does not appear in the in-app inbox.
- **S9** The database accepts `admin_announcement` in `notifications.event_type` through migration `0013`, without changing `notification_preferences`.
- **S10** The admin panel gains a "Notificaciones" section with target selector (all or one user), four channel checkboxes (at least one required), title, message, TOTP, review step and per-channel result summary.
- **S11** The in-app notification card shows the broadcast title and the body under the `admin_announcement` label.
- **S12** `uv run ruff check .`, `uv run mypy src` and focused tests pass; frontend lint/typecheck and focused Vitest tests pass.

## Tasks

- T1 (S1-S7, S9) domain, service, adapters, router, migration and composition; route: inline; status: done; evidence: `uv run pytest`, `uv run ruff check`, `uv run mypy src`.
- T2 (S8, S11) notification repository filter and in-app label/title; route: inline; status: done; evidence: DB test added (skipped without `TEST_DATABASE_URL`), frontend tests.
- T3 (S10) admin panel section, API client, sidebar, labels and styles; route: inline; status: done; evidence: `npm test`, `npm run typecheck`, ESLint, Prettier, boundaries.
- T4 (S12) backend tests and frontend tests; route: inline; status: done; evidence: backend 811 passed, frontend 272 passed.

## Log

- L1 (user, verbatim): "Crea un endpoint y añade al panel de admin una sección para enviar notificaciones, donde se escoja que tipo de plataforma será en la que lo reciban los usuarios, en apliacion, correo, sms o telegram, 1 o varias, tambien que se pueda escoger el usuario al que le llegará el correo o si a todos"
- D1: TOTP step-up is required for consistency with every existing administrative mutation; SMS remains simulated as documented in A3 of `market_data`.
- D2: The implementation lives in the `admin` module; the outbound adapter reuses `market_data.Notifier` and its configured senders.
- V1: Backend `uv run pytest -q` -> 811 passed, 49 skipped (all DB tests, including the new repository test, require `TEST_DATABASE_URL`), 15 xfailed.
- V2: Backend `uv run ruff check` and `uv run mypy src` pass.
- V3: Frontend `npm test` -> 60 files, 272 tests passed; `npm run typecheck`, targeted ESLint, Prettier, `check:boundaries` and `api:check` pass.

