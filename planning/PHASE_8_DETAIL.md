# Phase 8 — Permissions & Polish (Detailed Execution Plan)

## Scope

Phase 8 addresses the top-priority gaps identified in the comprehensive codebase audit. It is organized into 6 self-contained work units, ordered by dependency.

---

## Step 1: Permission System (CRUD + Enforcement)

### 1.1 Update UserActionPermission model

**File**: `app/models/user_action_permission.py`

Add fields:
- `is_active: bool = Field(default=True)` — allows revoking without row deletion
- `updated_at: datetime = Field(...)` — timestamp for last modification

### 1.2 Permission service

**File**: `app/services/permission_service.py`

Functions:
- `grant_permission(db, user_id, action_id, granted_by)` — create UserActionPermission row
- `revoke_permission(db, permission_id)` — set is_active=False
- `list_permissions(db, user_id=None, action_id=None, skip=0, limit=100)` — filterable list
- `check_permission(db, user_id, action_id) -> bool` — admin users always True; standard users check active UserActionPermission rows

### 1.3 Permission schemas

**File**: `app/schemas/permission.py`

- `GrantPermissionRequest(user_id: UUID, action_id: UUID)`
- `PermissionResponse(id, user_id, action_id, is_active, created_at, updated_at)` with `from_attributes=True`

### 1.4 Permission API endpoints

**File**: `app/api/v1/permissions.py`

| Method | Path | Auth | Response | Status |
|--------|------|------|----------|--------|
| POST | /permissions | require_admin | PermissionResponse | 201 |
| GET | /permissions | require_admin | list[PermissionResponse] | 200 |
| DELETE | /permissions/{id} | require_admin | — | 204 |

Supports query params: `user_id`, `action_id`, `skip`, `limit`.

### 1.5 Enforcement in execution engine

**File**: `app/services/execution_engine.py`

In `execute_action()` and `execute_dry_run()`: after basic validation but before execution, call:

```python
if not permission_service.check_permission(db, user_id, action.id):
    raise ForbiddenException(detail="No permission to execute this action")
```

Admin users bypass this check (check_permission returns True for admin).

### 1.6 Router update

Add `permissions_router` to `app/api/v1/router.py`.

### 1.7 Tests

- `tests/unit/test_permission_service.py` — 6 tests: grant, revoke, list, check_permission admin True, check_permission standard with permission, check_permission standard without permission
- `tests/integration/test_permissions_api.py` — 6 tests: grant admin, grant standard user 403, list, revoke, revoked user cannot execute, permission check during execution

### 1.8 Alembic migration

Run autogenerate to capture `is_active` and `updated_at` field additions on `user_action_permissions` table.

---

## Step 2: Action Archive/Restore Endpoints

### 2.1 Add service methods

**File**: `app/services/action_service.py`

- `archive_action(db, action_id)` — set `is_archived=True`, raise NotFoundException if missing, BadRequestException if already archived
- `restore_action(db, action_id)` — set `is_archived=False`, raise NotFoundException if missing, BadRequestException if already not archived

### 2.2 Add API endpoints

**File**: `app/api/v1/actions.py`

| Method | Path | Auth | Response | Status |
|--------|------|------|----------|--------|
| PATCH | /actions/{id}/archive | require_admin | ActionResponse | 200 |
| PATCH | /actions/{id}/restore | require_admin | ActionResponse | 200 |

### 2.3 Tests

- `tests/unit/test_action_service.py` — add `test_archive_action`, `test_archive_already_archived`, `test_restore_action`, `test_restore_not_archived`
- `tests/integration/test_actions_api.py` — add integration tests for both endpoints

---

## Step 3: Seed Admin User + Startup Data

### 3.1 Seed admin user

**File**: `app/main.py` (update lifespan)

Add logic to create a default admin user if no admin exists:
```python
with Session(engine) as db:
    admin = db.exec(select(User).where(User.role == UserRole.ADMIN)).first()
    if not admin:
        admin_user = User(
            email=settings.DEFAULT_ADMIN_EMAIL or "admin@accounts.local",
            username="admin",
            hashed_password=hash_password(settings.DEFAULT_ADMIN_PASSWORD or "Admin123!"),
            full_name="Default Admin",
            role=UserRole.ADMIN,
        )
        db.add(admin_user)
        db.commit()
```

### 3.2 Seed Retained Earnings account

**File**: `app/main.py` (update lifespan — extend)

Add logic to create essential accounts if the chart is empty:
- "Retained Earnings" (Equity) — used by `close_period()`

This ensures Retained Earnings exists before any period is closed.

### 3.3 Config additions

**File**: `app/core/config.py`

Add settings:
- `DEFAULT_ADMIN_EMAIL: str = "admin@accounts.local"`
- `DEFAULT_ADMIN_PASSWORD: str = "Admin123!"`

### 3.4 Tests

- `tests/unit/test_config.py` — add test for new config fields
- No separate test for seed logic — covered by integration tests that depend on admin existing

---

## Step 4: Code Quality Cleanup

### 4.1 Remove `__import__()` hacks in production code

**File**: `app/services/execution_engine.py`

Replace:
```python
assert_period_open(db, __import__("datetime").datetime.now(__import__("datetime").timezone.utc))
```
with a proper top-level import:
```python
from datetime import datetime, timezone
...
assert_period_open(db, datetime.now(timezone.utc))
```

### 4.2 Move Account import to top

**File**: `app/services/reporting_service.py`

Move `from app.models.account import Account` from line 229 to the top import block.

### 4.3 Remove unused `create_db_and_tables`

**File**: `app/core/database.py`

Either remove the unused function or add a comment noting it's for future use.

### 4.4 Fix `datetime.min` usage in balance sheet

**File**: `app/services/reporting_service.py`

Replace `datetime.min` with `datetime(2000, 1, 1, tzinfo=timezone.utc)`.

### 4.5 Tests

No new tests needed for code quality changes — verified by existing tests still passing.

---

## Step 5: Validation Improvements

### 5.1 LoginRequest validation

**File**: `app/schemas/auth.py`

Add `Field(..., min_length=1)` to both `username` and `password` fields.

### 5.2 ManualEntryItem decimal precision

**File**: ``app/schemas/execution.py`

Add `max_digits=19, decimal_places=4` to `amount` field.

### 5.3 Period create model validation

**File**: `app/schemas/reporting.py`

Add `@model_validator(mode="after")` to `FiscalPeriodCreateRequest` to validate `end_date > start_date` at the schema level.

### 5.4 Tests

- Update `test_definition_validator.py` and integration tests if schema changes affect existing flows

---

## Step 6: Pagination & Filtering Gaps

### 6.1 Periods list pagination

**File**: `app/api/v1/periods.py`

Add `skip` and `limit` query parameters to `GET /periods`.

### 6.2 Journal entries list filters

**File**: `app/api/v1/journal_entries.py`

Add query parameters: `start_date`, `end_date`, `user_id` — pass through to `journal_entry_service.list_journal_entries()`.

### 6.3 Tests

- Update integration tests for periods and journal entries to cover pagination/filtering

---

## Implementation Order

```
1a. Alembic migration for permission model changes
1b. app/schemas/permission.py
1c. app/services/permission_service.py
1d. app/api/v1/permissions.py + router update
1e. Enforcement in execution_engine.py + main.py lifespan update for seed data
1f. tests/unit/test_permission_service.py + tests/integration/test_permissions_api.py
---
2a. Archive/restore in action_service.py
2b. action API endpoints update
2c. tests for archive/restore
---
3a. Seed admin user + Retained Earnings in main.py lifespan
3b. Config additions
---
4a. __import__ cleanup + code quality fixes
5a. Validation schema updates
6a. Pagination/filtering endpoint updates
---
7. Full test suite run + coverage check
```

---

## Acceptance Criteria

Phase 8 is complete when:

- ✅ `POST /permissions` (admin) — grants user permission to execute action
- ✅ `GET /permissions` (admin) — lists with filters
- ✅ `DELETE /permissions/{id}` (admin) — revokes (soft)
- ✅ Standard user cannot execute an action without permission (403)
- ✅ Admin user bypasses permission checks
- ✅ `PATCH /actions/{id}/archive` — archives action
- ✅ `PATCH /actions/{id}/restore` — restores action
- ✅ Seed admin user created on first startup if none exists
- ✅ Retained Earnings account seeded on first startup
- ✅ No `__import__()` hacks in production code
- ✅ `LoginRequest` validates non-empty username/password
- ✅ `ManualEntryItem.amount` validates decimal precision
- ✅ `FiscalPeriodCreateRequest` validates end_date > start_date
- ✅ `GET /periods` supports skip/limit pagination
- ✅ `GET /journal-entries` supports date range filtering
- ✅ `poetry run pytest -v` — all tests pass
- ✅ `poetry run pytest --cov` — coverage >= 85%
