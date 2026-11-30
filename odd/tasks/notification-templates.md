# Feature: Spanish notification templates

Objective: replace the generic `Event: <type>` bodies with Spanish, event-specific content for email, in-app, SMS and Telegram, with a safe fallback and no schema change.
Branch: `main`. Delivery: uncommitted work units in the backend and `../front-acccionesUD`. Test runner: `uv run pytest`; frontend: `npm test`.

## Specs

- **S1** Every rendered notification exposes `title`, `body`, `subject`, `email_text`, `email_html`, `sms_text`, `telegram_text` and `severity` (`info`, `success`, `warning`, `error`).
- **S2** Content is Spanish only; no locale parameter or database change is introduced.
- **S3** `admin_announcement` uses the administrator's `title` and `message` verbatim; channel limits may truncate SMS only.
- **S4** `price_changes`, `order_executions`, `order_updates`, `market_open`, `market_close`, `market_schedule_changes`, `balance_changes`, `daily_summary`, `broker_link_updates` and `proposal_updates` have specific Spanish templates.
- **S5** `order_updates` resolves the `cause` to a specific title/body; unknown causes fall back to a neutral order update.
- **S6** `proposal_updates` distinguishes status changes and new proposal messages; `broker_link_updates` distinguishes link statuses.
- **S7** `balance_changes` distinguishes transfers (`direction` + `amount` + `currency`) from account activity fills (`side` + `symbol` + `qty` + `price`).
- **S8** Missing or invalid payload values never raise; unknown event types use a neutral fallback.
- **S9** Email has a personalized subject, plain text and escaped HTML; Telegram uses escaped HTML; SMS is clipped to 160 characters.
- **S10** `GET /api/v1/notifications` returns `title`, `body`, `severity` and `action_url` alongside the existing fields.
- **S11** The notification panel displays the rendered title/body/severity and keeps the previous payload fallback for old notices.
- **S12** `uv run ruff check .`, `uv run mypy src` and focused backend/frontend tests pass.

## Tasks

- T1 (S1-S9) template catalog and renderer with pure tests; route: inline; status: done; evidence: `tests/market_data/test_notification_templates.py`.
- T2 (S9) wire Brevo, SMTP, Telegram and log senders; route: inline; status: done; evidence: `tests/market_data/test_senders.py`.
- T3 (S10-S11) expose rendered fields and update the panel; route: inline; status: done; evidence: `NotificationOut`, `NotificationsPanel`, frontend test.
- T4 (S12) run backend and frontend checks; route: inline; status: done.

## Log

- L1 (user, verbatim): "Si me gusta, hazlo, no agregues lo del idioma o locate, todo será en español, empieza"
- D1: No migration, no locale, no admin-editable templates, no unread/read state. CTA links use the configurable `FRONTEND_URL` (default `https://front-acccionesud.onrender.com`) and point to `/dashboard`; SMS carries no link to preserve its length.
- D2: Rendering stays in the market_data domain and senders call it directly; in-app rendering happens in `NotificationOut` on read.
- V1: Full backend `uv run pytest -q` -> 822 passed, 49 skipped (DB tests without `TEST_DATABASE_URL`), 15 xfailed; after the CTA change, `tests/market_data` -> 117 passed, 1 skipped.
- V2: `uv run ruff check` and `uv run mypy src` pass.
- V3: `npm test` -> 60 files, 273 tests passed; `npm run typecheck`, targeted ESLint and Prettier pass.

