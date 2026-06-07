# Immutable Accounting System — Incremental Build Plan

## TDD Workflow for Every Phase

Each phase follows the same 4-step cycle:

1. **Write Tests First** — Define expected behavior through failing tests
2. **Implement** — Write the minimum code to pass
3. **Verify** — Run tests, confirm green
4. **Refactor** — Clean up while keeping tests green

Tests are tiered:

| Tier | Type | What it covers |
|------|------|----------------|
| Unit | Service/repo logic | Parsing, validation, balance checks, edge cases |
| Integration | API endpoints | Request → response, auth guards, status codes |
| Fixture | Seed data + factories | Repeatable, isolated test data for all tiers |

---

## Phase 0: Test Infrastructure
**Core**: Testing framework, fixtures, factories, CI configuration.

**TDD Setup**:
- pytest + pytest-asyncio configured
- Test DB (SQLite in-memory or dedicated PostgreSQL)
- AsyncClient fixture for API testing
- SQLModel model factories (using factory_boy or custom)
- Auth fixture: pre-built JWT tokens for admin + standard user roles
- `pytest --cov --cov-report=term-missing` configured
- Coverage floor set (aim: 90%+ for business logic)

**Deliverables**:
- `conftest.py` with all shared fixtures
- `tests/factories/` — model factories for every entity
- `tests/conftest.py` — session override, auth fixtures
- `pyproject.toml` test config
- A single `pytest` command runs everything
- First test: `test_health_check` proving the stack works

**Depends on**: Nothing

---

## Phase 1: Foundation & Data Models
**Core**: App skeleton, all SQLModel entities, Alembic, config, error framework.

**TDD Approach**:
1. Write tests for model validation (constraints, required fields, defaults)
2. Write tests for config loading (env vars, defaults)
3. Write tests for error handlers (404, validation errors, domain exceptions)
4. Implement models, config, error framework
5. All tests pass

**Deliverables**:
- `main.py` FastAPI app with CORS, health check, structured logging
- Config loader (pydantic-settings, `.env` support)
- All SQLModel models: `User`, `Account`, `Action`, `ActionVersion`, `Transaction`, `ActionLog`, `ScheduledAction`, `UserActionPermission`
- Data dictionary with fields, types, constraints, indexes per model
- Alembic initial migration
- Custom exception classes + global exception handlers (RFC 7807)
- API versioning prefix (`/v1/`)

**Tests**: Model constraints, config loading, error handler responses (unit)

**Depends on**: Phase 0

---

## Phase 2: User & Auth System
**Core**: Full user lifecycle, JWT auth, RBAC, password management.

**TDD Approach**:
1. Write tests for registration (valid/invalid data, duplicate email)
2. Write tests for login (valid credentials, wrong password, inactive user)
3. Write tests for token validation (expired, malformed, missing)
4. Write tests for RBAC guards (admin vs standard user)
5. Write tests for user CRUD (update profile, change password, deactivate)
6. Implement endpoints + services
7. All tests pass

**Deliverables**:
- `POST /v1/auth/register` — create user
- `POST /v1/auth/login` — JWT token pair (access + refresh)
- `POST /v1/auth/refresh` — rotate refresh token
- `GET /v1/users/me` — current user profile
- `PATCH /v1/users/me` — update own profile
- `PATCH /v1/users/me/password` — change password
- `GET /v1/users` — list users (admin)
- `PATCH /v1/users/{id}/deactivate` — deactivate user (admin)
- `PATCH /v1/users/{id}/reactivate` — reactivate user (admin)
- Role enum: `admin`, `standard_user`
- RBAC dependencies: `require_admin`, `require_role`
- Password hashing with bcrypt
- Seed script for default admin user (run separately, not in Phase 1)

**Tests**: Auth flows (integration), RBAC permission checks (integration), password hashing (unit), token lifecycle (unit)

**Depends on**: Phase 0, Phase 1

---

## Phase 3: Chart of Accounts
**Core**: Account CRUD with type validation, hierarchy support.

**TDD Approach**:
1. Write tests for account creation (valid/invalid types, duplicate names)
2. Write tests for account deactivation (active check prevents use in actions)
3. Write tests for parent-child account hierarchy
4. Write tests that admin-only guard works
5. Implement endpoints
6. All tests pass

**Deliverables**:
- `POST /v1/accounts` — create account (admin only)
- `GET /v1/accounts` — list all (with optional `?type=` filter, `?include_inactive=true`)
- `GET /v1/accounts/{id}` — single account with children (if hierarchical)
- `PATCH /v1/accounts/{id}` — update name, type, parent_id (admin)
- `PATCH /v1/accounts/{id}/deactivate` — deactivate (prevents use in new actions)
- `PATCH /v1/accounts/{id}/activate` — reactivate
- Account type enum: `asset`, `liability`, `equity`, `income`, `expense`
- Optional `parent_id` on Account for hierarchy + rollups
- Validation: unique name per type, no circular parent references, valid type

**Tests**: CRUD (integration), hierarchy validation (unit), type validation (unit), admin guard (integration)

**Depends on**: Phase 0, Phase 1, Phase 2

---

## Phase 4: Actions — Definition & Versioning
**Core**: Action CRUD, multi-version support, definition validation.

**TDD Approach**:
1. Write tests for action creation (valid definition_json structure)
2. Write tests for version creation (auto-increment, set active)
3. Write tests for version activation (switch active version)
4. Write tests for definition validation (DR == CR, accounts exist, valid entry structure)
5. Write tests for input variable resolution (definition references `input.*`)
6. Implement endpoints
7. All tests pass

**Deliverables**:
- `POST /v1/actions` — create action with initial version (admin)
- `GET /v1/actions` — list actions
- `GET /v1/actions/{id}` — view action + all its versions
- `POST /v1/actions/{id}/versions` — create new version (auto-increment, becomes active)
- `GET /v1/actions/{id}/versions/active` — fetch active version definition
- `PATCH /v1/actions/{id}/versions/{version_id}/activate` — switch active version
- Definition validation:
  - Must have 2+ entries
  - Sum DR == Sum CR
  - All referenced accounts must exist and be active
  - All referenced accounts must be unique per side (no DR twice)
  - Amount expressions must follow schema (`input.field`, literal numbers, or `input.field * X`)
- Pydantic models for definition_json schema validation

**Tests**: Definition validation (unit), version lifecycle (integration), account resolution (unit), admin guard (integration)

**Depends on**: Phase 0, Phase 1, Phase 2, Phase 3

---

## Phase 5: Ledger & Action Execution Engine
**Core**: Execute actions, immutable transactions, audit trail, journal entries, reversals.

**TDD Approach**:
1. Write tests for action execution (happy path — DR/CR created correctly)
2. Write tests for dry-run (no side effects, returns preview)
3. Write tests for balance validation (imbalanced definition → 400)
4. Write tests for reversal (creates inverse DR/CR, references original)
5. Write tests for manual journal entry (admin bypasses action, posts directly)
6. Write tests for audit log (tracks action, version, user, status, transactions)
7. Write tests for idempotency (same key → same result, no duplicate)
8. Write tests for concurrency (two simultaneous executions don't corrupt)
9. Write tests for DB-level immutability (UPDATE/DELETE rejected on transactions)
10. Implement execution engine
11. All tests pass

**Deliverables**:
- `POST /v1/actions/{id}/execute` — trigger action with input + optional idempotency key
- `POST /v1/actions/{id}/execute/dry-run` — preview without committing
- `POST /v1/transactions/reverse` — reverse a given transaction (admin)
- `POST /v1/journal-entries` — manual journal entry (admin, for corrections)
- `GET /v1/journal-entries` — list journal entries
- `GET /v1/journal-entries/{id}` — single entry with its transaction lines
- `GET /v1/logs` — audit trail (paginated, filterable by action, user, date range)
- `GET /v1/logs/{id}` — single log with its transactions
- JournalEntry entity: groups transaction lines with description, reference, date
- Action Execution Engine:
  1. Resolve input variables against definition
  2. Validate DR == CR (balanced)
  3. Resolve accounts by name (must be active)
  4. Create JournalEntry → TransactionLines
  5. Create ActionLog referencing the journal entry
  6. Wrap in DB transaction; rollback on any failure
- Idempotency: key TTL of 24h, returns cached result on replay
- DB trigger or application-level guard: no UPDATE/DELETE on `transaction_lines`
- `REPEATABLE READ` isolation level for execution

**Tests**: Full execution flow (integration), reversal math (unit), dry-run isolation (integration), idempotency replay (integration), immutability enforcement (integration), concurrency (integration), audit log completeness (integration)

**Depends on**: Phase 0, Phase 1, Phase 2, Phase 3, Phase 4

---

## Phase 6: Reporting & Period Management
**Core**: Financial reports, fiscal year, period closing, data export.

**TDD Approach**:
1. Write tests for trial balance (correct DR/CR sums per account)
2. Write tests for income statement (revenue - expense = net)
3. Write tests for balance sheet (assets = liabilities + equity)
4. Write tests for cash flow (cash account changes)
5. Write tests for period closing (locks period, calculates retained earnings)
6. Write tests for fiscal year boundaries
7. Write tests for CSV export format
8. Implement reports + period management
9. All tests pass

**Deliverables**:
- `GET /v1/reports/trial-balance?start_date=&end_date=` — DR/CR per account
- `GET /v1/reports/income-statement?start_date=&end_date=` — revenue, expense, net
- `GET /v1/reports/balance-sheet?as_of_date=` — assets, liabilities, equity
- `GET /v1/reports/cashflow?start_date=&end_date=` — cash movement
- All reports support `?format=csv` export
- `GET /v1/periods` — list fiscal periods
- `POST /v1/periods` — create fiscal period (admin)
- `POST /v1/periods/{id}/close` — close period (admin):
  - Lock: no new entries in closed period
  - Calculate retained earnings
  - Generate closing journal entry (zero out income/expense to retained earnings)
- `POST /v1/periods/{id}/reopen` — reopen (admin, with warning log)

**Tests**: Report calculations (integration with seeded data), CSV output (unit), period lock enforcement (integration), retained earnings generation (integration)

**Depends on**: Phase 0, Phase 1, Phase 2, Phase 3, Phase 4, Phase 5

---

## Phase 7: Scheduler Engine
**Core**: Cron-based and one-time scheduled action execution.

**TDD Approach**:
1. Write tests for schedule creation (cron expression validation)
2. Write tests for schedule execution (due action gets executed)
3. Write tests for idempotency guard (no double execution)
4. Write tests for schedule lifecycle (activate, deactivate, delete)
5. Implement scheduler
6. All tests pass

**Deliverables**:
- `POST /v1/scheduled-actions` — create schedule (admin): type (cron/interval/one-time), value, action_id, input_payload, start_date, end_date
- `GET /v1/scheduled-actions` — list schedules
- `PATCH /v1/scheduled-actions/{id}/activate` — enable
- `PATCH /v1/scheduled-actions/{id}/deactivate` — disable
- `DELETE /v1/scheduled-actions/{id}` — remove
- Background loop (APScheduler or asyncio): polls due actions every 60s, executes via Phase 5 engine
- Idempotency: execution window lock (prevents double-trigger within window)
- Failed executions: logged in action_logs with status=failure, retry up to 3 times

**Tests**: Schedule CRUD (integration), execution trigger (integration with mock engine), idempotency guard (integration), retry logic (unit)

**Depends on**: Phase 0, Phase 1, Phase 2, Phase 3, Phase 4, Phase 5

---

## Phase 8: Permissions & Polish
**Core**: Action-level user permissions, archiving, seed data, documentation.

**TDD Approach**:
1. Write tests for granular permission assignment (user X can use action Y)
2. Write tests for permission check during execution
3. Write tests for archive pattern across entities
4. Write tests for seed data integrity
5. Implement permissions + polish
6. All tests pass

**Deliverables**:
- `POST /v1/permissions` — assign user-action permission (admin)
- `GET /v1/permissions` — list permissions (with user + action filters)
- `DELETE /v1/permissions/{id}` — revoke permission
- Permission check in execution endpoint: standard users can only execute permitted actions
- Soft-delete / archive pattern: `PATCH /v1/actions/{id}/archive`, `PATCH /v1/users/{id}/archive` etc.
- Rate limiting: slow down repeated failed requests
- Seed data scripts: demo chart of accounts, sample actions ("Add Kitchen Expense", "Pay Vendor"), default admin user
- README with setup, run, test instructions
- OpenAPI docs cleanup, response models

**Tests**: Permission enforcement (integration), archive cascade rules (unit), seed data consistency (integration)

**Depends on**: Phase 0, Phase 2, Phase 3, Phase 4, Phase 5

---

## Dependency Graph

```
Phase 0 ──► Phase 1 ──► Phase 2 ──► Phase 3 ──► Phase 4 ──► Phase 5 ──► Phase 6
(test infr.)                                                       │            │
                                                                   │            │
                                                                   ├──► Phase 7 ─┘
                                                                   │
                                                                   └──► Phase 8
```

Each phase produces a functional, testable increment with all tests passing. Phases 6, 7, and 8 can be parallelized after Phase 5 is complete.

## Running Tests

```bash
pytest                       # all tests
pytest -m unit               # unit tests only
pytest -m integration        # integration tests only
pytest --cov --cov-report=term-missing  # coverage report
```

Every commit must keep all tests green.
