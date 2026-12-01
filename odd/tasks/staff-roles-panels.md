# Feature: Staff roles and own panels

Objective: merge `auditor` and `analyst` into `auditor_analyst`, add `director`, give each new role read access to the admin panels their own front tab shows, and let an administrator create the three staff account types from one endpoint that returns the TOTP secret for authenticator enrollment.
Branch: `feat/staff-roles-panels`. Delivery: work-unit commits. Test runners: `uv run pytest` (DB tests require `TEST_DATABASE_URL`), `uv run ruff check .`, `uv run mypy src`.

## Specs

- **S1** Roles move from `investor, broker, administrator, auditor, analyst` to `investor, broker, administrator, director, auditor_analyst`. The migration `0015_staff_roles_panels` inserts `director` and `auditor_analyst`, reassigns every existing `auditor` and `analyst` row in `role_assignments` to `auditor_analyst`, deletes the two obsolete roles, and restores the previous shape on downgrade (destructive for rows it created).
- **S2** `auditor_analyst` receives `admin:audit`, `admin:audit:log`, `admin:compliance`, `admin:compliance:read`, `admin:bi` and `admin:users:read`. It never receives `admin:fees`, `admin:users`, `admin:halts`, `admin:markets` or `admin:rbac`.
- **S3** `director` receives `admin:commissions`, `admin:fees`, `admin:fees:read`, `admin:bi` and `admin:users:read`. It never receives `admin:audit`, `admin:audit:log`, `admin:compliance`, `admin:compliance:read`, `admin:users`, `admin:halts`, `admin:markets` or `admin:rbac`.
- **S4** `administrator` keeps every existing permission and receives `admin:audit:log`, `admin:users:read` and `admin:fees:read`. `investor` and `broker` grants are unchanged.
- **S5** `ADMIN_PERMISSION_ROLES` is the closed allowlist for administrative grants: `admin:audit`, `admin:audit:log`, `admin:compliance` and `admin:compliance:read` allow `administrator` and `auditor_analyst`; `admin:bi` and `admin:users:read` allow `administrator`, `auditor_analyst` and `director`; `admin:commissions`, `admin:fees` and `admin:fees:read` allow `administrator` and `director`. `protect_permission` rejects any other `admin:*` grant with `409 PROTECTED_PERMISSION`.
- **S6** `GET /api/v1/admin/users` and `GET /api/v1/admin/users/{user_id}` require `admin:users:read`. `GET /api/v1/admin/audit-log` requires `admin:audit:log`. `GET /api/v1/admin/fee-schedules` and `GET /api/v1/admin/fee-schedules/{scope}/versions` require `admin:fees:read`. `GET /api/v1/admin/commissions` accepts `administrator` and `director`. Every other write guard keeps its current permission.
- **S7** `POST /api/v1/admin/users/staff` accepts `role` (`administrator`, `director`, `auditor_analyst`) plus the existing registration fields; it requires `admin:users` and the `administrator` role. It creates the user with that role assignment and returns `201 {"user_id", "account_status", "role", "totp_secret", "otpauth_uri"}`.
- **S8** Staff creation generates a base32 TOTP secret, stores only its Fernet ciphertext in `users.totp_secret_enc`, leaves `totp_confirmed_at` null so the first login still verifies the code and issues recovery codes, and appends `staff_account_created` with payload `{"role": "<code>"}` to `admin_audit_log`.
- **S9** The legacy `POST /api/v1/admin/users/administrators` keeps its current response (`user_id`, `account_status`), audit action `administrator_created` and lazy TOTP enrollment. The response never exposes the secret or the ciphertext for that path.
- **S10** `UserDirectoryQueryIn.role` accepts the five current role codes; the frontend repositories are not modified.
- **S11** `.kiro` specs record the new role set, the panel permission matrix and the staff endpoint; `uv run ruff check .`, `uv run mypy src` and the non-DB suite pass. DB-backed migration and access tests are written and run when a disposable PostgreSQL 16 is available.
- **S12** Director reads the `Resumen & Métricas` section: `GET /api/v1/admin/kpis` accepts `director` through `admin:bi`, and `GET /api/v1/admin/users` through `admin:users:read` supplies the pending-broker information. Broker activation stays `admin:users` + `administrator`.
- **S13** Migration `0016_director_control_grants` grants `admin:fees` to `director` (create/cancel fee versions, TOTP step-up) and `admin:compliance` to `auditor_analyst` (restrict/lift with TOTP, generate reports without TOTP).
- **S14** Unrelated controls stay administrator-only: `admin:users`, `admin:halts`, `admin:markets`, `admin:rbac`. The closed allowlist admits only the grants of S12 and S13.

## Tasks

- T1 (S1-S5) permission allowlist, migration `0015`, role/seed tests; route: inline; status: done; evidence: `migrations/versions/0015_staff_roles_panels.py`, `tests/migrations/test_staff_roles.py`, DB migration tests pass.
- T2 (S6, S10) endpoint guards and schema role literals; route: inline; status: done; evidence: `admin:users:read`, `admin:audit:log`, `admin:fees:read` guards; access matrix passes.
- T3 (S7-S9) staff account service, TOTP provisioning, audit action, HTTP contract and unit/API tests; route: inline; status: done; evidence: `POST /admin/users/staff`, encrypted secret, `staff_account_created`, 14 unit/API tests and 1 DB test pass.
- T4 (S11) spec updates, OpenAPI/access matrices and full validation; route: inline; status: done; evidence: `.kiro` amendments, 921 tests with disposable PostgreSQL 16, `ruff` and `mypy` clean.
- T5 (S12-S14) director KPI and directory read, director fee control, auditor_analyst compliance control and allowlist update; route: inline; status: done; evidence: migration `0016_director_control_grants`, access matrix and seven-module journey; 921 tests pass with DB and `ruff`/`mypy` clean.

## Log

- L1 (user, verbatim): "Quiero agregar nuevos endpoints y modificar unos roles de la base de datos, juntar auditor y analyst, que se junten los permisos de ambos y además agregar un rol director, el nuevo rol combinado de auditor y analyst y el nuevo direcor tendrán un panel propio, analyst-auditor tendrá acceso a los paneles del admin llamados "Cumplimiento" y los de auditoria llamados "Auditoría consolidada" y "Bitácora de auditoría" y director tendría acceso al panel Comisiones y Tarifas y Versiones para que ajustes los permisos de cada rol según la necesidad de que en su pestaña del front aparezca la misma info que se ve en esos paneles, otra cosa, estos nuevos usuarios deben ser creados desde el panel de admin, modifica "Alta de Administradores" cambiale el nombre algo más acorde y permite que se puedan crear los 3 tipos de usuarios con sus respectivos datos, auditor-analyst, director y administrador, tambien esa vista debe dar totp_secret  para que las personas que usen esas cuentas puedan vincular sus dispositivos authenticator para darles el código TOTP que usarán al momento de iniciar sesión o generar cambios, crea los respectivos endpoint y migraciones necesarias, recuerda lo de los permisos, no toques front, eso lo hará otro equipo que se encargará de integrara los cambios que hagas en el back y base de datos"
- D1 (user): the merged role code is `auditor_analyst`.
- D2: the new roles get read access to the panels; writes stay with `administrator`. The panel tab must show the same information, not perform control actions.
- D3: `auditor` and `analyst` are removed and their assignments are migrated, not kept alongside the merged role.
- D4: the legacy administrators endpoint stays as a compatibility alias; the new staff endpoint is the contract for the renamed admin view.
- V1: `uv run ruff check .` and `uv run mypy src` pass (410 source files).
- V2: non-DB suite `uv run pytest -q` -> 864 passed, 57 skipped (DB unset).
- V3: disposable PostgreSQL 16 (`tests/db`, port 55432) `uv run pytest -q` -> 921 passed, including revisions 0001-0015, the role/assignment migration, the access matrix and the seven-module journey.
- V4: DB tests caught a downgrade ordering defect (`auditor`/`analyst` inserted while the new CHECK was still active). Reordered to drop `ck_roles_code` before restoring the obsolete rows; rerun green.
- V5: staff creation persists the Fernet ciphertext, leaves `totp_confirmed_at` null and writes `staff_account_created` with `{"role"}`; the legacy endpoint keeps lazy enrollment.
- C1: commit `8b4e4ef` holds the merged role, `director`, revision `0015`, the closed allowlist and the role/spec evidence.
- C2: commit `7435e31` holds the granular panel read guards, the staff endpoint, TOTP provisioning and the HTTP/DB tests.
- R1: native assessment returned `medium/under_budget`; it was raised to `high` for security and migration impact. The candidate consent envelope was declined by the user for this change (`declined_this_candidate`), so no review record was created and ordinary repository policy owns delivery.
- L2 (user, verbatim): "Otra cosa, director debe tener acceso a la información que tiene la sección  Resumen & Métricas de admin, y haz la opcion B"
- D5 (user): option B. `director` gets `admin:fees` (create/cancel versions with TOTP) and `admin:compliance` goes to `auditor_analyst` (restrict/lift with TOTP, generate reports). `director` also gets `admin:bi` for the KPI section and `admin:users:read` for the pending-broker information and directory search; broker activation stays `admin:users` + `administrator`.
- V6: revision `0016_director_control_grants` applies on top of 0015; the original 33-character revision id was shortened because `alembic_version.version_num` is `varchar(32)`.
- V7: full suite with disposable PostgreSQL 16 -> 921 passed; `ruff` and `mypy` clean.
- C3: this revision's commit holds migration `0016`, the allowlist rename to `ADMIN_PERMISSION_ROLES`, the access matrix updates and the spec revisions.
