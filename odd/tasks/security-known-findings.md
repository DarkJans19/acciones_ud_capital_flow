# Feature: Resolve known security findings (AUD-01..AUD-06)

Objective: fix the six findings marked `xfail(strict=True)` in `tests/security/test_known_findings.py`, remove the markers and keep the full suite green.
Branch: `main`. Delivery: uncommitted work units. Test runner: `uv run pytest`.

## Specs

- **S1 AUD-01**: `OPTIONS /api/v1/users/me` with `Access-Control-Request-Method: PATCH` returns 200; `PATCH` is in the CORS allow-method list.
- **S2 AUD-02**: login bodies with empty/invalid/oversized email or empty password return 422 before `AuthService.login` is called.
- **S3 AUD-03**: `/commissions/quote` rejects `qty` or `price` above a finite upper bound with 422 instead of reaching decimal overflow/500.
- **S4 AUD-04**: malformed WebSocket frames close with 1003/1007/1008 or return a JSON error; no `AttributeError`/`JSONDecodeError` escapes.
- **S5 AUD-05**: each WebSocket message revalidates the access token; a revoked session cannot subscribe and closes with 1008.
- **S6 AUD-06**: repeated failed logins hit a bounded application-level budget and return 429; successful login resets the budget.
- **S7** Remove every `xfail` marker from `tests/security/test_known_findings.py`; the tests must pass as normal assertions.
- **S8** `uv run ruff check .`, `uv run mypy src` and `uv run pytest` pass.

## Tasks

- T1 (S1) add `PATCH` to CORS; route: inline; status: done.
- T2 (S2) validate `LoginIn`; route: inline; status: done.
- T3 (S3) bound quote decimals; route: inline; status: done.
- T4 (S4-S5) harden WebSocket parsing and revalidate auth; route: inline; status: done.
- T5 (S6) add login throttle and wire it; route: inline; status: done.
- T6 (S7-S8) remove xfail markers and run full checks; route: inline; status: done.

## Log

- L1 (user, verbatim): "Si, corrigelos y prueba despues de que pasen"
- D1: Login throttling is in-process (per worker) with a configurable window; a shared store is a later production concern.
- D2: WebSocket reauthentication happens per received message, not only at handshake.
- V1: `tests/security/test_known_findings.py` -> 15 passed without `xfail`.
- V2: Full `uv run pytest -q` -> 839 passed, 49 skipped (DB tests without `TEST_DATABASE_URL`), no xfailed.
- V3: `uv run ruff check` and `uv run mypy src` pass.
- V4: Added `tests/identity/unit/test_login_throttle.py`; targeted run -> 16 passed with the security file.

