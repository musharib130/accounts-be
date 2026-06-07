# Phase 1 — Foundation & Data Models (Detailed Execution Plan)

## Step 0: Review Phase 0 Deliverables

Before starting, confirm these files exist and are correct:
- `pyproject.toml` — with all deps, pytest config, coverage settings
- `app/__init__.py`
- `app/main.py` — FastAPI app with `/health` endpoint
- `app/core/__init__.py`
- `app/core/config.py` — Settings class
- `app/core/database.py` — engine
- `app/models/__init__.py`
- `app/api/__init__.py`
- `app/api/deps.py` — `get_db` dependency
- `tests/__init__.py`
- `tests/conftest.py` — with all fixtures
- `tests/factories/__init__.py`
- `tests/factories/base.py` — SQLModelFactory base
- `tests/test_health.py`

---

## Step 1: Directory Structure to Create

```
tests/unit/
tests/unit/__init__.py
tests/unit/models/
tests/unit/models/__init__.py

app/models/user.py
app/models/account.py
app/models/action.py
app/models/action_version.py
app/models/journal_entry.py
app/models/transaction_line.py
app/models/action_log.py
app/models/scheduled_action.py
app/models/user_action_permission.py

app/core/exceptions.py
app/core/__init__.py          (update if needed)

app/api/v1/
app/api/v1/__init__.py
app/api/v1/router.py
app/api/v1/health.py

tests/factories/user_factory.py
tests/factories/account_factory.py
tests/factories/action_factory.py
tests/factories/action_version_factory.py
tests/factories/journal_entry_factory.py
tests/factories/transaction_line_factory.py
tests/factories/action_log_factory.py
tests/factories/scheduled_action_factory.py
tests/factories/user_action_permission_factory.py

tests/unit/models/test_user_model.py
tests/unit/models/test_account_model.py
tests/unit/models/test_action_model.py
tests/unit/models/test_action_version_model.py
tests/unit/models/test_journal_entry_model.py
tests/unit/models/test_transaction_line_model.py
tests/unit/models/test_action_log_model.py
tests/unit/models/test_scheduled_action_model.py
tests/unit/models/test_user_action_permission_model.py
tests/unit/test_config.py
tests/unit/test_exceptions.py

tests/integration/
tests/integration/__init__.py
tests/integration/test_health_api.py
```

---

## Step 2: Data Dictionary — All Models

### 2.1 User (`app/models/user.py`)

```python
class User(SQLModel, table=True):
    __tablename__ = "users"

    id: uuid.UUID          # PK, default=uuid4
    email: str             # unique, indexed, max_length=255
    username: str          # unique, indexed, max_length=100
    hashed_password: str   # max_length=255
    full_name: str         # max_length=255
    role: UserRole         # enum: admin, standard_user, default=standard_user
    is_active: bool        # default=True
    created_at: datetime   # default=utcnow
    updated_at: datetime   # default=utcnow, onupdate=utcnow
```

**Indexes**: ix_users_email (unique), ix_users_username (unique)

**Validation rules**:
- email: must match email pattern
- username: 3-100 chars, alphanumeric + underscore
- full_name: 1-255 chars, not empty
- role: must be valid UserRole enum value

### 2.2 Account (`app/models/account.py`)

```python
class Account(SQLModel, table=True):
    __tablename__ = "accounts"

    id: uuid.UUID          # PK, default=uuid4
    name: str              # unique, max_length=255
    type: AccountType      # enum: asset, liability, equity, income, expense
    parent_id: uuid.UUID | None  # FK -> accounts.id, null OK
    is_active: bool        # default=True
    created_at: datetime   # default=utcnow
    updated_at: datetime   # default=utcnow, onupdate=utcnow
```

**Indexes**: ix_accounts_name (unique), ix_accounts_type, ix_accounts_parent_id

**Validation rules**:
- name: 1-255 chars, not empty
- type: must be valid AccountType
- parent_id: must not reference itself; must exist; type should match (optional constraint)
- No circular parent references

### 2.3 Action (`app/models/action.py`)

```python
class Action(SQLModel, table=True):
    __tablename__ = "actions"

    id: uuid.UUID          # PK, default=uuid4
    name: str              # unique, max_length=255
    description: str | None # optional, max_length=1000
    created_by: uuid.UUID  # FK -> users.id
    active_version_id: uuid.UUID | None  # FK -> action_versions.id, null OK
    is_archived: bool      # default=False
    created_at: datetime   # default=utcnow
    updated_at: datetime   # default=utcnow, onupdate=utcnow
```

**Indexes**: ix_actions_name (unique), ix_actions_created_by

### 2.4 ActionVersion (`app/models/action_version.py`)

```python
class ActionVersion(SQLModel, table=True):
    __tablename__ = "action_versions"

    id: uuid.UUID          # PK, default=uuid4
    action_id: uuid.UUID   # FK -> actions.id
    version_number: int    # 1-based, auto-incremented per action
    definition_json: dict  # JSON column
    is_active: bool        # default=False
    created_at: datetime   # default=utcnow
```

**Indexes**: ix_action_versions_action_id, UNIQUE(action_id, version_number), UNIQUE(action_id, is_active) — only one active version per action

**Validation rules**:
- version_number >= 1
- definition_json must be valid dict with "entries" array
- Each entry must have: type (DR/CR), account (str), amount (str with input. prefix or number)

### 2.5 JournalEntry (`app/models/journal_entry.py`)

```python
class JournalEntry(SQLModel, table=True):
    __tablename__ = "journal_entries"

    id: uuid.UUID          # PK, default=uuid4
    description: str       # max_length=500
    reference: str | None  # optional, max_length=100
    entry_date: datetime   # default=utcnow
    created_by: uuid.UUID  # FK -> users.id
    created_at: datetime   # default=utcnow
```

### 2.6 TransactionLine (`app/models/transaction_line.py`)

```python
class TransactionLine(SQLModel, table=True):
    __tablename__ = "transaction_lines"

    id: uuid.UUID          # PK, default=uuid4
    journal_entry_id: uuid.UUID  # FK -> journal_entries.id
    account_id: uuid.UUID  # FK -> accounts.id
    type: LineType         # enum: DR, CR
    amount: Decimal        # DECIMAL(19,4)
    created_at: datetime   # default=utcnow
```

**Indexes**: ix_txn_lines_journal_entry_id, ix_txn_lines_account_id, ix_txn_lines_account_created (account_id, created_at)

**Immutability**: This table must never allow UPDATE or DELETE at the DB level.

### 2.7 ActionLog (`app/models/action_log.py`)

```python
class ActionLog(SQLModel, table=True):
    __tablename__ = "action_logs"

    id: uuid.UUID          # PK, default=uuid4
    action_id: uuid.UUID   # FK -> actions.id
    action_version_id: uuid.UUID  # FK -> action_versions.id
    journal_entry_id: uuid.UUID | None  # FK -> journal_entries.id, null OK
    triggered_by: uuid.UUID  # FK -> users.id
    idempotency_key: str | None  # optional, unique, max_length=255
    status: LogStatus      # enum: pending, success, failure, default=pending
    error_message: str | None  # optional
    metadata: dict | None  # optional JSON
    created_at: datetime   # default=utcnow
```

**Indexes**: ix_action_logs_action_id, ix_action_logs_triggered_by, ix_action_logs_idempotency_key (unique)

### 2.8 ScheduledAction (`app/models/scheduled_action.py`)

```python
class ScheduledAction(SQLModel, table=True):
    __tablename__ = "scheduled_actions"

    id: uuid.UUID          # PK, default=uuid4
    action_id: uuid.UUID   # FK -> actions.id
    schedule_type: ScheduleType  # enum: cron, interval, one_time
    schedule_value: str    # e.g. "0 9 * * 1" for cron, "3600" for interval seconds
    input_payload: dict    # JSON, default={}
    is_active: bool        # default=True
    start_date: datetime | None  # optional
    end_date: datetime | None    # optional
    created_at: datetime   # default=utcnow
    updated_at: datetime   # default=utcnow, onupdate=utcnow
```

**Indexes**: ix_scheduled_actions_action_id

### 2.9 UserActionPermission (`app/models/user_action_permission.py`)

```python
class UserActionPermission(SQLModel, table=True):
    __tablename__ = "user_action_permissions"

    id: uuid.UUID          # PK, default=uuid4
    user_id: uuid.UUID     # FK -> users.id
    action_id: uuid.UUID   # FK -> actions.id
    created_at: datetime   # default=utcnow
```

**Indexes**: UNIQUE(user_id, action_id)

---

## Step 3: Enums

Create these enums in their respective model files or in a shared location:

```python
# app/models/__init__.py or inline

class UserRole(str, enum.Enum):
    ADMIN = "admin"
    STANDARD_USER = "standard_user"

class AccountType(str, enum.Enum):
    ASSET = "asset"
    LIABILITY = "liability"
    EQUITY = "equity"
    INCOME = "income"
    EXPENSE = "expense"

class LineType(str, enum.Enum):
    DR = "DR"
    CR = "CR"

class LogStatus(str, enum.Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILURE = "failure"

class ScheduleType(str, enum.Enum):
    CRON = "cron"
    INTERVAL = "interval"
    ONE_TIME = "one_time"
```

---

## Step 4: Error Handling Framework (`app/core/exceptions.py`)

### Exception Classes

```python
class AppException(Exception):
    """Base exception for all application errors."""
    def __init__(self, detail: str, status_code: int = 500, code: str = "internal_error"):
        self.detail = detail
        self.status_code = status_code
        self.code = code

class NotFoundException(AppException):
    def __init__(self, detail: str = "Resource not found"):
        super().__init__(detail=detail, status_code=404, code="not_found")

class ValidationException(AppException):
    def __init__(self, detail: str = "Validation error"):
        super().__init__(detail=detail, status_code=422, code="validation_error")

class UnauthorizedException(AppException):
    def __init__(self, detail: str = "Not authenticated"):
        super().__init__(detail=detail, status_code=401, code="unauthorized")

class ForbiddenException(AppException):
    def __init__(self, detail: str = "Forbidden"):
        super().__init__(detail=detail, status_code=403, code="forbidden")

class ConflictException(AppException):
    def __init__(self, detail: str = "Resource already exists"):
        super().__init__(detail=detail, status_code=409, code="conflict")

class BadRequestException(AppException):
    def __init__(self, detail: str = "Bad request"):
        super().__init__(detail=detail, status_code=400, code="bad_request")
```

### Global Exception Handlers

Register handlers in `main.py`:
- `app_exception_handler` — catches AppException, returns RFC 7807 JSON
- `validation_exception_handler` — catches FastAPI ValidationError, returns structured errors
- `generic_exception_handler` — catches unhandled exceptions, returns 500

### RFC 7807 Response Format

```json
{
  "type": "about:blank",
  "title": "Not Found",
  "status": 404,
  "detail": "Resource not found",
  "instance": "/v1/accounts/abc",
  "code": "not_found"
}
```

---

## Step 5: Update `app/main.py`

Changes needed:
1. Add CORS middleware
2. Add structured logging (use standard logging module)
3. Add request ID middleware (uuid per request)
4. Register exception handlers
5. Include v1 router
6. Keep existing `/health` under v1 prefix

```python
# Pseudocode for main.py updates
app = FastAPI(title=..., version=...)

app.add_middleware(CORSMiddleware, allow_origins=["*"], ...)

app.include_router(v1_router, prefix="/v1")

# Exception handlers
@app.exception_handler(AppException)
@app.exception_handler(RequestValidationError)
@app.exception_handler(Exception)
```

The existing `/health` endpoint should move to `app/api/v1/health.py` and be registered under the v1 router.

---

## Step 6: Update `app/core/config.py`

Add any missing fields:
```python
# Already exists from Phase 0:
# APP_NAME, DEBUG, DATABASE_URL, SECRET_KEY, ACCESS_TOKEN_EXPIRE_MINUTES,
# REFRESH_TOKEN_EXPIRE_DAYS, API_V1_PREFIX

# Add these:
CORS_ORIGINS: list[str] = ["*"]
LOG_LEVEL: str = "INFO"
```

---

## Step 7: Alembic Setup

```bash
poetry run alembic init alembic
```

Then edit `alembic/env.py`:
- Set `sqlalchemy.url` from settings
- Import all models so autogenerate detects them: `from app.models import *` or import SQLModel metadata

```bash
poetry run alembic revision --autogenerate -m "initial"
poetry run alembic upgrade head
```

---

## Step 8: Unit Tests Plan

### 8.1 Model Tests

Each model test file follows the same pattern. Here's every test case needed:

**`tests/unit/models/test_user_model.py`** (10 tests)

| # | Test Name | What It Tests | Expected |
|---|-----------|---------------|----------|
| 1 | `test_user_creation` | Create a valid User with all fields | All fields match, id is UUID, created_at set |
| 2 | `test_user_default_role` | Role defaults to standard_user | user.role == UserRole.STANDARD_USER |
| 3 | `test_user_default_is_active` | is_active defaults to True | user.is_active is True |
| 4 | `test_user_email_unique_constraint` | Duplicate email raises IntegrityError (DB level) | IntegrityError or validator raises |
| 5 | `test_user_username_unique_constraint` | Duplicate username raises IntegrityError | IntegrityError |
| 6 | `test_user_email_max_length` | Email > 255 chars raises | ValidationError |
| 7 | `test_user_username_min_length` | Username < 3 chars raises | ValidationError |
| 8 | `test_user_invalid_role` | Invalid role string raises | ValidationError |
| 9 | `test_user_email_format` | Invalid email format raises | ValidationError |
| 10 | `test_user_with_null_fields` | Null required fields raises | IntegrityError |

**`tests/unit/models/test_account_model.py`** (10 tests)

| # | Test Name | What It Tests | Expected |
|---|-----------|---------------|----------|
| 1 | `test_account_creation` | Create valid Account | All fields match |
| 2 | `test_account_default_is_active` | is_active defaults True | True |
| 3 | `test_account_name_unique` | Duplicate name raises | IntegrityError |
| 4 | `test_account_invalid_type` | Invalid type raises | ValidationError |
| 5 | `test_account_parent_id_null` | parent_id can be null | account.parent_id is None |
| 6 | `test_account_with_parent` | parent_id references another account | parent_id set correctly |
| 7 | `test_account_parent_self_reference` | parent_id == own id raises | ValidationError |
| 8 | `test_account_parent_nonexistent` | parent_id pointing to missing account raises | IntegrityError |
| 9 | `test_account_name_empty` | Empty name raises | ValidationError |
| 10 | `test_account_name_too_long` | Name > 255 chars raises | ValidationError |

**`tests/unit/models/test_action_model.py`** (6 tests)

| # | Test Name | What It Tests | Expected |
|---|-----------|---------------|----------|
| 1 | `test_action_creation` | Create valid Action | All fields match |
| 2 | `test_action_default_is_archived` | is_archived defaults False | False |
| 3 | `test_action_name_unique` | Duplicate name raises | IntegrityError |
| 4 | `test_action_active_version_null` | active_version_id can be null after creation | None |
| 5 | `test_action_created_by_required` | Null created_by raises | IntegrityError |
| 6 | `test_action_description_optional` | Description can be null | action.description is None |

**`tests/unit/models/test_action_version_model.py`** (8 tests)

| # | Test Name | What It Tests | Expected |
|---|-----------|---------------|----------|
| 1 | `test_action_version_creation` | Create valid ActionVersion | All fields match |
| 2 | `test_action_version_number_positive` | version_number >= 1 | OK |
| 3 | `test_action_version_number_zero` | version_number == 0 raises | ValidationError |
| 4 | `test_action_version_default_active` | is_active defaults False | False |
| 5 | `test_action_version_unique_per_action` | Same action + version raises | IntegrityError |
| 6 | `test_action_version_definition_json` | definition_json is stored as dict | Correct dict returned |
| 7 | `test_action_version_invalid_definition` | Non-dict definition raises | ValidationError |
| 8 | `test_action_version_action_required` | Null action_id raises | IntegrityError |

**`tests/unit/models/test_journal_entry_model.py`** (5 tests)

| # | Test Name | What It Tests | Expected |
|---|-----------|---------------|----------|
| 1 | `test_journal_entry_creation` | Create valid JournalEntry | All fields match |
| 2 | `test_journal_entry_default_entry_date` | entry_date defaults to now | Not None |
| 3 | `test_journal_entry_description_required` | Null description raises | IntegrityError |
| 4 | `test_journal_entry_reference_optional` | reference can be null | None |
| 5 | `test_journal_entry_created_by_required` | Null created_by raises | IntegrityError |

**`tests/unit/models/test_transaction_line_model.py`** (7 tests)

| # | Test Name | What It Tests | Expected |
|---|-----------|---------------|----------|
| 1 | `test_transaction_line_creation` | Create valid TransactionLine | All fields match |
| 2 | `test_transaction_line_valid_types` | Both DR and CR are valid | OK for both |
| 3 | `test_transaction_line_invalid_type` | Invalid line type raises | ValidationError |
| 4 | `test_transaction_line_amount_decimal` | Amount is stored as Decimal | type is Decimal |
| 5 | `test_transaction_line_journal_entry_required` | Null journal_entry_id raises | IntegrityError |
| 6 | `test_transaction_line_account_required` | Null account_id raises | IntegrityError |
| 7 | `test_transaction_line_amount_positive` | Amount should be positive for both DR/CR | ValidationError for negative |

**`tests/unit/models/test_action_log_model.py`** (7 tests)

| # | Test Name | What It Tests | Expected |
|---|-----------|---------------|----------|
| 1 | `test_action_log_creation` | Create valid ActionLog | All fields match |
| 2 | `test_action_log_default_status` | status defaults to pending | LogStatus.PENDING |
| 3 | `test_action_log_status_transition` | Can set success/failure | OK |
| 4 | `test_action_log_idempotency_key_unique` | Duplicate key raises | IntegrityError |
| 5 | `test_action_log_idempotency_key_optional` | Can be null | OK |
| 6 | `test_action_log_journal_entry_null` | journal_entry_id can be null before execution | None |
| 7 | `test_action_log_metadata_json` | metadata is stored as dict | Correct dict returned |

**`tests/unit/models/test_scheduled_action_model.py`** (7 tests)

| # | Test Name | What It Tests | Expected |
|---|-----------|---------------|----------|
| 1 | `test_scheduled_action_creation` | Create valid ScheduledAction | All fields match |
| 2 | `test_scheduled_action_default_active` | is_active defaults True | True |
| 3 | `test_scheduled_action_valid_types` | cron, interval, one_time all valid | OK |
| 4 | `test_scheduled_action_invalid_type` | Invalid type raises | ValidationError |
| 5 | `test_scheduled_action_dates_optional` | start_date/end_date can be null | Both None |
| 6 | `test_scheduled_action_input_payload_empty` | input_payload defaults {} | {} |
| 7 | `test_scheduled_action_action_required` | Null action_id raises | IntegrityError |

**`tests/unit/models/test_user_action_permission_model.py`** (4 tests)

| # | Test Name | What It Tests | Expected |
|---|-----------|---------------|----------|
| 1 | `test_permission_creation` | Create valid permission | All fields match |
| 2 | `test_permission_unique_pair` | Same user+action raises | IntegrityError |
| 3 | `test_permission_different_actions` | Same user, different action is OK | OK |
| 4 | `test_permission_user_required` | Null user_id raises | IntegrityError |

### 8.2 Config Tests (`tests/unit/test_config.py`)

| # | Test Name | What It Tests | Expected |
|---|-----------|---------------|----------|
| 1 | `test_config_defaults` | Settings loads with defaults | APP_NAME matches, DEBUG is False |
| 2 | `test_config_custom_env` | Env vars override defaults (monkeypatch) | DEBUG becomes True |
| 3 | `test_config_database_url_default` | DATABASE_URL has default | "sqlite:///./accounts.db" |
| 4 | `test_config_api_prefix` | API_V1_PREFIX is "/v1" | "/v1" |

### 8.3 Exception Tests (`tests/unit/test_exceptions.py`)

| # | Test Name | What It Tests | Expected |
|---|-----------|---------------|----------|
| 1 | `test_app_exception_defaults` | Base exception with defaults | status_code=500, code="internal_error" |
| 2 | `test_not_found_exception` | NotFoundException | status_code=404, code="not_found" |
| 3 | `test_validation_exception` | ValidationException | status_code=422, code="validation_error" |
| 4 | `test_unauthorized_exception` | UnauthorizedException | status_code=401, code="unauthorized" |
| 5 | `test_forbidden_exception` | ForbiddenException | status_code=403, code="forbidden" |
| 6 | `test_conflict_exception` | ConflictException | status_code=409, code="conflict" |
| 7 | `test_bad_request_exception` | BadRequestException | status_code=400, code="bad_request" |
| 8 | `test_custom_detail_message` | Custom detail message passed | detail matches input |
| 9 | `test_exception_str_method` | str(ex) returns detail | str(ex) == ex.detail |

---

## Step 9: Integration Test Plan

### 9.1 Health API (`tests/integration/test_health_api.py`)

| # | Test Name | What It Tests | Expected |
|---|-----------|---------------|----------|
| 1 | `test_health_endpoint_exists` | GET /v1/health | 200, {"status": "ok"} |
| 2 | `test_health_endpoint_no_auth` | Health does not require auth | 200 (no auth header) |

### 9.2 Error Handler Tests (`tests/integration/test_error_handlers.py`)

| # | Test Name | What It Tests | Expected |
|---|-----------|---------------|----------|
| 1 | `test_404_not_found` | GET /v1/nonexistent | 404, JSON with code="not_found" |
| 2 | `test_422_validation_error` | Send invalid data to endpoint | 422, JSON with validation details |
| 3 | `test_500_internal_error` | Trigger unhandled error | 500, JSON with code="internal_error" (detail sanitized) |

---

## Step 10: Factory Classes

### Base Factory (already created in Phase 0)

```python
# tests/factories/base.py
class SQLModelFactory:
    class Meta:
        abstract = True

    @classmethod
    def _create(cls, model_class, *args, _session=None, **kwargs):
        instance = model_class(*args, **kwargs)
        if _session:
            _session.add(instance)
            _session.commit()
            _session.refresh(instance)
        return instance
```

### Per-Model Factories

Each factory class in `tests/factories/{model}_factory.py` follows this pattern:

```python
import uuid
from datetime import datetime, timezone
from app.models.user import User, UserRole

class UserFactory(SQLModelFactory):
    @staticmethod
    def build(**overrides) -> User:
        defaults = dict(
            id=uuid.uuid4(),
            email=f"user{uuid.uuid4().hex[:8]}@example.com",
            username=f"user_{uuid.uuid4().hex[:8]}",
            hashed_password="$2b$12$hashedpasswordplaceholder",
            full_name="Test User",
            role=UserRole.STANDARD_USER,
            is_active=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        defaults.update(overrides)
        return User(**defaults)

    @staticmethod
    def create(_session, **overrides):
        instance = UserFactory.build(**overrides)
        _session.add(instance)
        _session.commit()
        _session.refresh(instance)
        return instance
```

Factories to create:

| Factory File | Model | Key Defaults |
|-------------|-------|-------------|
| `user_factory.py` | User | unique email/username per call using uuid hex |
| `account_factory.py` | Account | unique name, type=ASSET, is_active=True |
| `action_factory.py` | Action | unique name, created_by required |
| `action_version_factory.py` | ActionVersion | action_id required, version=1, valid definition_json |
| `journal_entry_factory.py` | JournalEntry | description="Test entry", created_by required |
| `transaction_line_factory.py` | TransactionLine | journal_entry_id + account_id required, type=DR, amount=Decimal("100.00") |
| `action_log_factory.py` | ActionLog | all FKs required |
| `scheduled_action_factory.py` | ScheduledAction | action_id required, type=CRON, value="0 9 * * 1" |
| `user_action_permission_factory.py` | UserActionPermission | user_id + action_id required |

---

## Step 11: Model `__init__.py` Exports

`app/models/__init__.py` should re-export all models and enums:

```python
from app.models.user import User, UserRole
from app.models.account import Account, AccountType
from app.models.action import Action
from app.models.action_version import ActionVersion
from app.models.journal_entry import JournalEntry
from app.models.transaction_line import TransactionLine, LineType
from app.models.action_log import ActionLog, LogStatus
from app.models.scheduled_action import ScheduledAction, ScheduleType
from app.models.user_action_permission import UserActionPermission

__all__ = [
    "User", "UserRole",
    "Account", "AccountType",
    "Action",
    "ActionVersion",
    "JournalEntry",
    "TransactionLine", "LineType",
    "ActionLog", "LogStatus",
    "ScheduledAction", "ScheduleType",
    "UserActionPermission",
]
```

---

## Step 12: Implementation Order

Execute in this exact sequence to minimize dependency issues:

```
1. app/core/exceptions.py          — no deps
2. tests/unit/test_exceptions.py   — tests for exceptions
3. app/models/ (all 9 files)       — depends on exceptions, depends on core
4. app/models/__init__.py          — exports
5. tests/factories/ (all 9 files)  — depends on all models
6. tests/unit/models/ (all 9 files) — depends on models + factories
7. tests/unit/test_config.py       — depends on config
8. app/api/v1/router.py            — depends on models
9. app/api/v1/health.py            — depends on router
10. Update app/main.py             — CORS, handlers, v1 router
11. tests/integration/             — depends on updated main.py
12. Alembic setup + migration      — depends on all models
```

---

## Step 13: Acceptance Criteria

Phase 1 is complete when:

- ✅ `poetry run pytest -v` — all ~65 tests pass (64 unit + 4 integration)
- ✅ `poetry run pytest --cov` — coverage >= 85%
- ✅ `poetry run alembic upgrade head` — database creates all tables
- ✅ `poetry run uvicorn app.main:app` — server starts
- ✅ `curl http://localhost:8000/v1/health` — returns `{"status": "ok"}`
- ✅ All exception handlers return RFC 7807 JSON
- ✅ Data dictionary exists documenting every field
