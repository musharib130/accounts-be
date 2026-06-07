# Phase 5 — Ledger & Action Execution Engine (Detailed Execution Plan)

## Step 0: Verify Dependencies

No new dependencies. All existing: FastAPI, SQLModel, Pydantic, bcrypt, pyjwt.

---

## Step 1: Directory Structure

New files:
```
app/schemas/
  execution.py                       — ExecuteRequest, JournalEntryResponse, TransactionLineResponse, Log schemas

app/services/
  execution_engine.py                — action execution, input resolution, DR/CR validation, JE creation
  journal_entry_service.py           — manual JE creation, reversal, JE queries
  action_log_service.py              — log listing + filtering

app/api/v1/
  execution.py                       — POST execute + dry-run
  journal_entries.py                 — CRUD for journal entries + reversal
  logs.py                            — audit log endpoints

tests/unit/
  test_execution_engine.py           — 12 unit tests
  test_journal_entry_service.py      — 6 unit tests
  test_action_log_service.py         — 4 unit tests

tests/integration/
  test_execution_api.py              — 8 tests (execute + dry-run + idempotency)
  test_journal_entries_api.py        — 6 tests (manual JE + reversal + list/get)
  test_logs_api.py                   — 4 tests (log listing + filtering)
```

Updated files:
```
app/api/v1/router.py                 — include 3 new routers
app/services/definition_validator.py — export validate_entry_structure for reuse
```

---

## Step 2: Input Resolution and Amount Computation

### amount_expression patterns (repeated from Phase 4)

| Pattern | Example | Resolved Value |
|---------|---------|----------------|
| `input.<field>` | `input.amount` | `input_data["amount"]` |
| literal number | `100.00` | `Decimal("100.00")` |
| `input.<field> * <num>` | `input.hours * 50` | `input_data["hours"] * 50` |

### Resolution algorithm

```python
def resolve_amount(expression: str, input_data: dict[str, Decimal]) -> Decimal:
    """Resolve an amount_expression to a concrete Decimal value."""
    # Pattern 1: input.field
    m = re.match(r"^input\.([a-zA-Z_][a-zA-Z0-9_]*)$", expression)
    if m:
        return input_data[m.group(1)]
    
    # Pattern 2: literal number
    try:
        return Decimal(expression)
    except:
        pass
    
    # Pattern 3: input.field * number
    m = re.match(
        r"^input\.([a-zA-Z_][a-zA-Z0-9_]*)\s*\*\s*(\d+(?:\.\d+)?)$",
        expression
    )
    if m:
        return input_data[m.group(1)] * Decimal(m.group(2))
    
    raise BadRequestException(detail=f"Cannot resolve amount expression: {expression}")
```

### DR/CR balance validation

After resolving all amounts across all entries, sum DR and CR amounts.
If `sum(DR) != sum(CR)`, raise `BadRequestException` (400).

---

## Step 3: Idempotency Design

- `idempotency_key` is an optional string field on `ActionLog` (unique constraint already in model)
- On execute, if `idempotency_key` is provided:
  1. Query `ActionLog` where `idempotency_key == key`
  2. If found and status is SUCCESS, load the associated `JournalEntry` and return it (safe replay)
  3. If found and status is FAILURE, re-execute (previous attempt failed)
  4. If not found, proceed with execution
- No explicit TTL cleanup in Phase 5 — rely on the unique constraint to prevent duplicates
- In production, a periodic cleanup would prune keys older than 24h (deferred to Phase 7)

---

## Step 4: Pydantic Schemas (`app/schemas/execution.py`)

```python
from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.transaction_line import LineType


class ExecuteRequest(BaseModel):
    input: dict[str, Decimal]
    idempotency_key: Optional[str] = Field(None, max_length=255)


class DryRunRequest(BaseModel):
    input: dict[str, Decimal]


class ManualEntryItem(BaseModel):
    type: LineType
    account_name: str = Field(..., min_length=1, max_length=255)
    amount: Decimal = Field(..., gt=0)


class JournalEntryCreateRequest(BaseModel):
    description: str = Field(..., min_length=1, max_length=500)
    reference: Optional[str] = Field(None, max_length=100)
    entry_date: Optional[datetime] = None
    lines: list[ManualEntryItem] = Field(..., min_length=2)


class ReverseRequest(BaseModel):
    journal_entry_id: UUID
    description: Optional[str] = Field(None, max_length=500)


class TransactionLineResponse(BaseModel):
    id: UUID
    journal_entry_id: UUID
    account_id: UUID
    type: LineType
    amount: Decimal
    created_at: datetime

    model_config = {"from_attributes": True}


class JournalEntryResponse(BaseModel):
    id: UUID
    description: str
    reference: Optional[str] = None
    entry_date: datetime
    created_by: UUID
    created_at: datetime
    lines: list[TransactionLineResponse] = []

    model_config = {"from_attributes": True}


class ActionLogResponse(BaseModel):
    id: UUID
    action_id: UUID
    action_version_id: UUID
    journal_entry_id: Optional[UUID] = None
    triggered_by: UUID
    idempotency_key: Optional[str] = None
    status: str
    error_message: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}
```

---

## Step 5: Execution Engine (`app/services/execution_engine.py`)

### resolve_amount

```python
import re
from decimal import Decimal

AMOUNT_LITERAL = re.compile(r"^\d+(?:\.\d+)?$")
AMOUNT_INPUT = re.compile(r"^input\.([a-zA-Z_][a-zA-Z0-9_]*)$")
AMOUNT_MULT = re.compile(r"^input\.([a-zA-Z_][a-zA-Z0-9_]*)\s*\*\s*(\d+(?:\.\d+)?)$")

def resolve_amount(expression: str, input_data: dict[str, Decimal]) -> Decimal:
    """Resolve amount expression against input values."""
    m = AMOUNT_INPUT.match(expression)
    if m:
        field = m.group(1)
        if field not in input_data:
            raise BadRequestException(detail=f"Missing input field: '{field}'")
        return input_data[field]
    
    if AMOUNT_LITERAL.match(expression):
        return Decimal(expression)
    
    m = AMOUNT_MULT.match(expression)
    if m:
        field = m.group(1)
        if field not in input_data:
            raise BadRequestException(detail=f"Missing input field: '{field}'")
        return input_data[field] * Decimal(m.group(2))
    
    raise BadRequestException(detail=f"Invalid amount expression: '{expression}'")
```

### execute_action

```python
def execute_action(
    db: Session, action_id: UUID, input_data: dict[str, Decimal],
    user_id: UUID, idempotency_key: str | None = None,
) -> JournalEntry:
    """Execute an action and return the resulting JournalEntry."""
    
    # 1. Idempotency check
    if idempotency_key:
        existing_log = db.exec(
            select(ActionLog).where(ActionLog.idempotency_key == idempotency_key)
        ).first()
        if existing_log:
            if existing_log.status == LogStatus.SUCCESS and existing_log.journal_entry_id:
                je = db.get(JournalEntry, existing_log.journal_entry_id)
                if je:
                    return je
            # If FAILURE, re-execute
    
    # 2. Load action + active version
    action = db.get(Action, action_id)
    if not action:
        raise NotFoundException(detail="Action not found")
    if action.is_archived:
        raise BadRequestException(detail="Cannot execute archived action")
    if not action.active_version_id:
        raise BadRequestException(detail="Action has no active version")
    
    version = db.get(ActionVersion, action.active_version_id)
    if not version:
        raise BadRequestException(detail="Active version not found")
    
    # 3. Resolve entries + validate balance
    definition = version.definition_json
    entries = definition.get("entries", [])
    if len(entries) < 2:
        raise BadRequestException(detail="Definition must have at least 2 entries")
    
    resolved_entries: list[dict] = []
    dr_total = Decimal("0")
    cr_total = Decimal("0")
    account_map: dict[str, Account] = {}
    
    for entry in entries:
        account_name = entry["account_name"]
        # Resolve account
        if account_name not in account_map:
            acct = db.exec(select(Account).where(Account.name == account_name)).first()
            if not acct:
                raise ValidationException(detail=f"Account '{account_name}' not found")
            if not acct.is_active:
                raise ValidationException(detail=f"Account '{account_name}' is not active")
            account_map[account_name] = acct
        
        amount = resolve_amount(entry["amount_expression"], input_data)
        entry_type = entry["type"]
        
        if entry_type == "DR":
            dr_total += amount
        else:
            cr_total += amount
        
        resolved_entries.append({
            "type": entry_type,
            "account": account_map[account_name],
            "amount": amount,
        })
    
    if dr_total != cr_total:
        raise BadRequestException(
            detail=f"Imbalanced: DR={dr_total}, CR={cr_total}"
        )
    
    # 4. Create JournalEntry
    je = JournalEntry(
        description=f"Action: {action.name}",
        created_by=user_id,
    )
    db.add(je)
    db.flush()
    
    # 5. Create TransactionLines
    for re_entry in resolved_entries:
        txn = TransactionLine(
            journal_entry_id=je.id,
            account_id=re_entry["account"].id,
            type=LineType(re_entry["type"]),
            amount=re_entry["amount"],
        )
        db.add(txn)
    
    # 6. Create ActionLog
    log = ActionLog(
        action_id=action_id,
        action_version_id=version.id,
        journal_entry_id=je.id,
        triggered_by=user_id,
        idempotency_key=idempotency_key,
        status=LogStatus.SUCCESS,
    )
    db.add(log)
    
    db.commit()
    db.refresh(je)
    return je
```

### execute_dry_run

```python
def execute_dry_run(
    db: Session, action_id: UUID, input_data: dict[str, Decimal], user_id: UUID,
) -> JournalEntry:
    """Execute action in a savepoint that is rolled back. Return preview JE."""
    # Use a nested transaction / savepoint
    savepoint = db.begin_nested()
    try:
        je = execute_action(db, action_id, input_data, user_id, idempotency_key=None)
        savepoint.rollback()
        # Detach JE from session so it can be accessed after rollback
        db.expire_all()
        return je
    except Exception:
        savepoint.rollback()
        raise
```

### reverse_journal_entry (moved to JE service, but signature here)

```python
def reverse_journal_entry(db: Session, journal_entry_id: UUID, description: str | None, user_id: UUID) -> JournalEntry:
    """Create reversal of a journal entry with inverse DR/CR."""
    original = db.get(JournalEntry, journal_entry_id)
    if not original:
        raise NotFoundException(detail="Journal entry not found")
    
    lines = db.exec(
        select(TransactionLine).where(TransactionLine.journal_entry_id == journal_entry_id)
    ).all()
    if not lines:
        raise BadRequestException(detail="Journal entry has no lines")
    
    rev_je = JournalEntry(
        description=description or f"Reversal of {original.description}",
        reference=f"REV-{original.id}",
        created_by=user_id,
    )
    db.add(rev_je)
    db.flush()
    
    for line in lines:
        rev_type = LineType.CR if line.type == LineType.DR else LineType.DR
        rev_line = TransactionLine(
            journal_entry_id=rev_je.id,
            account_id=line.account_id,
            type=rev_type,
            amount=line.amount,
        )
        db.add(rev_line)
    
    db.commit()
    db.refresh(rev_je)
    return rev_je
```

---

## Step 6: Journal Entry Service (`app/services/journal_entry_service.py`)

```python
def create_manual_journal_entry(db: Session, request: JournalEntryCreateRequest, user_id: UUID) -> JournalEntry:
    """Create a journal entry with manual lines. Validates DR == CR at service level (redundant with Pydantic but explicit)."""

def get_journal_entry(db: Session, journal_entry_id: UUID) -> JournalEntry:
    """Get a journal entry with its transaction lines loaded."""

def get_journal_entries(db: Session, skip=0, limit=100) -> list[JournalEntry]:
    """List journal entries (newest first)."""

def get_journal_entry_lines(db: Session, journal_entry_id: UUID) -> list[TransactionLine]:
    """Get transaction lines for a journal entry."""
```

### create_manual_journal_entry

```python
def create_manual_journal_entry(db, request, user_id):
    # Validate accounts exist + are active
    dr_total = Decimal("0")
    cr_total = Decimal("0")
    for line_item in request.lines:
        acct = db.exec(select(Account).where(Account.name == line_item.account_name)).first()
        if not acct:
            raise ValidationException(detail=f"Account '{line_item.account_name}' not found")
        if not acct.is_active:
            raise ValidationException(detail=f"Account '{line_item.account_name}' is not active")
        if line_item.type == LineType.DR:
            dr_total += line_item.amount
        else:
            cr_total += line_item.amount
    
    if dr_total != cr_total:
        raise BadRequestException(detail=f"Imbalanced: DR={dr_total}, CR={cr_total}")
    
    je = JournalEntry(
        description=request.description,
        reference=request.reference,
        entry_date=request.entry_date or datetime.now(timezone.utc),
        created_by=user_id,
    )
    db.add(je)
    db.flush()
    
    for line_item in request.lines:
        acct = db.exec(select(Account).where(Account.name == line_item.account_name)).first()
        txn = TransactionLine(
            journal_entry_id=je.id,
            account_id=acct.id,
            type=line_item.type,
            amount=line_item.amount,
        )
        db.add(txn)
    
    db.commit()
    db.refresh(je)
    return je
```

---

## Step 7: Action Log Service (`app/services/action_log_service.py`)

```python
def get_action_logs(
    db: Session,
    action_id: UUID | None = None,
    triggered_by: UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[ActionLog]:
    query = select(ActionLog)
    if action_id:
        query = query.where(ActionLog.action_id == action_id)
    if triggered_by:
        query = query.where(ActionLog.triggered_by == triggered_by)
    if date_from:
        query = query.where(ActionLog.created_at >= date_from)
    if date_to:
        query = query.where(ActionLog.created_at <= date_to)
    query = query.order_by(desc(ActionLog.created_at)).offset(skip).limit(limit)
    return db.exec(query).all()


def get_action_log(db: Session, log_id: UUID) -> ActionLog:
    log = db.get(ActionLog, log_id)
    if not log:
        raise NotFoundException(detail="Action log not found")
    return log
```

---

## Step 8: Endpoints

### execution.py — prefix: `/actions/{action_id}/execute`

| Method | Path | Handler | Auth | Request | Response | Status |
|--------|------|---------|------|---------|----------|--------|
| POST | /actions/{action_id}/execute | `execute_endpoint` | get_current_user | ExecuteRequest | JournalEntryResponse | 201 |
| POST | /actions/{action_id}/execute/dry-run | `dry_run_endpoint` | get_current_user | DryRunRequest | JournalEntryResponse | 200 |

### journal_entries.py — prefix: `/journal-entries`

| Method | Path | Handler | Auth | Request | Response | Status |
|--------|------|---------|------|---------|----------|--------|
| POST | /journal-entries | `create_journal_entry_endpoint` | require_admin | JournalEntryCreateRequest | JournalEntryResponse | 201 |
| GET | /journal-entries | `list_journal_entries_endpoint` | get_current_user | — | list[JournalEntryResponse] | 200 |
| GET | /journal-entries/{id} | `get_journal_entry_endpoint` | get_current_user | — | JournalEntryResponse | 200 |
| POST | /journal-entries/reverse | `reverse_journal_entry_endpoint` | require_admin | ReverseRequest | JournalEntryResponse | 201 |

### logs.py — prefix: `/logs`

| Method | Path | Handler | Auth | Request | Response | Status |
|--------|------|---------|------|---------|----------|--------|
| GET | /logs | `list_logs_endpoint` | get_current_user | — | list[ActionLogResponse] | 200 |
| GET | /logs/{id} | `get_log_endpoint` | get_current_user | — | ActionLogResponse | 200 |

### Query params

**GET /v1/journal-entries**: `skip` (int, default 0), `limit` (int, default 100, max 200)

**GET /v1/logs**: 
- `action_id` (UUID, optional)
- `triggered_by` (UUID, optional)
- `date_from` (datetime, optional)
- `date_to` (datetime, optional)
- `skip` (int, default 0)
- `limit` (int, default 100, max 200)

---

## Step 9: Unit Tests

### 9.1 `test_execution_engine.py` (12 tests)

All use `db_session`.

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_execute_action_success` | Create action with v1, create Cash + Revenue accounts | execute_action(db, id, {"amount": D("100")}, user_id) | JE created with 2 lines, ActionLog status=SUCCESS |
| 2 | `test_execute_action_missing_input_field` | Definition uses input.amount, no amount in input | execute_action(db, id, {}, user_id) | BadRequestException |
| 3 | `test_execute_action_imbalanced` | Definition where DR != CR amounts | execute_action(db, id, {"a": D("100")}, user_id) | BadRequestException |
| 4 | `test_execute_action_account_not_found` | Definition references nonexistent account | execute_action(db, id, {"a": D("100")}, user_id) | ValidationException |
| 5 | `test_execute_action_inactive_account` | Account exists but deactivated | execute_action(db, id, {"a": D("100")}, user_id) | ValidationException |
| 6 | `test_execute_action_archived` | Action is archived | execute_action(db, id, {"a": D("100")}, user_id) | BadRequestException |
| 7 | `test_execute_action_no_active_version` | Action with no versions | execute_action(db, id, {"a": D("100")}, user_id) | BadRequestException |
| 8 | `test_execute_dry_run` | Valid execution | execute_dry_run(db, id, ..., user_id) | Returned JE has correct properties; no ActionLog or TransactionLine persisted |
| 9 | `test_reverse_journal_entry` | Existing JE with lines | reverse_journal_entry(db, je_id, "rev", user_id) | New JE with inverse DR/CR, amounts match |
| 10 | `test_reverse_journal_entry_not_found` | Random UUID | reverse_journal_entry(db, random, ..., user_id) | NotFoundException |
| 11 | `test_idempotency_replay` | Execute with key, execute again with same key | execute_action twice with same key | Same JE returned, no duplicate rows |
| 12 | `test_idempotency_replay_returns_same_je_id` | First execution creates JE, second returns same ID | execute_action twice | je.id is identical |

### 9.2 `test_journal_entry_service.py` (6 tests)

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_create_manual_journal_entry` | Create Cash + Revenue accounts | create_manual_journal_entry(db, req, user_id) | JE created, 2 lines, DR=CR |
| 2 | `test_create_manual_journal_entry_imbalanced` | DR != CR | create_manual_journal_entry(db, req, user_id) | BadRequestException |
| 3 | `test_create_manual_journal_entry_nonexistent_account` | Unknown account name | create_manual_journal_entry(db, req, user_id) | ValidationException |
| 4 | `test_get_journal_entry_with_lines` | Existing JE | get_journal_entry(db, je_id) | Returns JE, lines populated |
| 5 | `test_get_journal_entry_not_found` | Random UUID | get_journal_entry(db, random) | NotFoundException |
| 6 | `test_list_journal_entries` | Create 3 JEs | get_journal_entries(db) | Returns 3 |

### 9.3 `test_action_log_service.py` (4 tests)

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_list_logs_default` | Execute 2 actions | get_action_logs(db) | Returns 2 |
| 2 | `test_list_logs_filter_by_action` | Execute action A + B | get_action_logs(db, action_id=A.id) | Returns 1 |
| 3 | `test_list_logs_filter_by_user` | Execute as user X | get_action_logs(db, triggered_by=X) | Returns 1 |
| 4 | `test_get_single_log` | Execute action | get_action_log(db, log.id) | Returns log with matching id |

---

## Step 10: Integration Tests

### 10.1 `test_execution_api.py` (8 tests)

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_execute_action` | Admin, create Cash/Revenue accounts, create action with input.amount | POST /v1/actions/{id}/execute (auth) with {"input": {"amount": 100}} | 201, journal entry with 2 lines, DR=CR=100 |
| 2 | `test_execute_action_no_auth` | No auth | POST /v1/actions/{id}/execute | 401 |
| 3 | `test_execute_action_dry_run` | Same setup as #1 | POST /v1/actions/{id}/execute/dry-run | 200, preview JE, no new ActionLog or TransactionLine in DB |
| 4 | `test_execute_action_imbalanced` | Definition with input.a and input.b, pass 100 and 50 | POST /v1/actions/{id}/execute (auth) | 400 |
| 5 | `test_execute_action_archived` | Archive action first | POST /v1/actions/{id}/execute | 400 |
| 6 | `test_execute_idempotency_same_key` | Execute with key=X, execute again with key=X | POST /v1/actions/{id}/execute twice | Both 201, same journal entry ID |
| 7 | `test_execute_idempotency_different_key` | Execute with key=X, execute with key=Y | POST /v1/actions/{id}/execute twice | Different journal entry IDs |
| 8 | `test_execute_action_multiplied_expression` | Definition with input.hours * 50, pass hours=10 | POST /v1/actions/{id}/execute | 201, amount=500 |

### 10.2 `test_journal_entries_api.py` (6 tests)

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_create_manual_journal_entry_admin` | Admin, Cash+Revenue accounts exist | POST /v1/journal-entries (admin) | 201, JE created |
| 2 | `test_create_manual_journal_entry_standard_user` | Std user | POST /v1/journal-entries (std) | 403 |
| 3 | `test_reverse_journal_entry_admin` | Existing JE | POST /v1/journal-entries/reverse (admin) | 201, inverse DR/CR |
| 4 | `test_reverse_journal_entry_standard_user` | Std user | POST /v1/journal-entries/reverse (std) | 403 |
| 5 | `test_list_journal_entries` | Execute some actions | GET /v1/journal-entries (auth) | 200, returns list |
| 6 | `test_get_journal_entry` | Execute action | GET /v1/journal-entries/{id} (auth) | 200, includes lines |

### 10.3 `test_logs_api.py` (4 tests)

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_list_logs` | Execute 3 actions | GET /v1/logs (auth) | 200, returns 3 |
| 2 | `test_list_logs_filter_by_action` | Execute action A + B | GET /v1/logs?action_id=A.id (auth) | 200, returns 1 |
| 3 | `test_list_logs_filter_by_user` | Execute as user X | GET /v1/logs?triggered_by=X (auth) | 200, returns 1 |
| 4 | `test_get_log` | Execute action | GET /v1/logs/{id} (auth) | 200, log with matching id |

---

## Step 11: Implementation Order

```
 1. app/schemas/execution.py                         — All request/response schemas
 2. app/services/execution_engine.py                  — resolve_amount, execute_action, execute_dry_run
 3. app/services/journal_entry_service.py             — manual JE + reversal + queries
 4. app/services/action_log_service.py                — list + filter logs
 5. tests/unit/test_execution_engine.py               — 12 unit tests
 6. tests/unit/test_journal_entry_service.py          — 6 unit tests
 7. tests/unit/test_action_log_service.py             — 4 unit tests
 8. app/api/v1/execution.py                           — execute + dry-run endpoints
 9. app/api/v1/journal_entries.py                     — JE CRUD + reversal
10. app/api/v1/logs.py                                — log endpoints
11. app/api/v1/router.py (update)                     — include 3 routers
12. tests/integration/test_execution_api.py           — 8 integration tests
13. tests/integration/test_journal_entries_api.py     — 6 integration tests
14. tests/integration/test_logs_api.py               — 4 integration tests
```

---

## Step 12: Acceptance Criteria

Phase 5 is complete when:

- ✅ `poetry run pytest -v` — all ~40 new tests pass (22 unit + 18 integration)
- ✅ `poetry run pytest --cov` — coverage >= 85%
- ✅ `POST /v1/actions/{id}/execute` (auth) — resolves inputs, validates balance, creates JE + txn lines + action log
- ✅ `POST /v1/actions/{id}/execute/dry-run` (auth) — returns preview without persisting
- ✅ `POST /v1/journal-entries` (admin) — manual JE with balance validation
- ✅ `POST /v1/journal-entries/reverse` (admin) — creates inverse DR/CR
- ✅ `GET /v1/journal-entries` — paginated list
- ✅ `GET /v1/journal-entries/{id}` — single entry with lines
- ✅ `GET /v1/logs` — paginated list with action/user/date filters
- ✅ `GET /v1/logs/{id}` — single log
- ✅ Idempotency: same key → same result, no duplicate
- ✅ Dry-run: no side effects in DB
- ✅ All prior phases' tests still pass
