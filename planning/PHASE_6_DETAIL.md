# Phase 6 — Reporting & Period Management (Detailed Execution Plan)

## Accounting Conventions

All amounts use `DECIMAL(19,4)` precision. Reports compute **normal balances**:

| Account Type | Normal Balance | Balance Formula |
|-------------|---------------|-----------------|
| Asset | DR | `SUM(DR) - SUM(CR)` |
| Expense | DR | `SUM(DR) - SUM(CR)` |
| Liability | CR | `SUM(CR) - SUM(DR)` |
| Equity | CR | `SUM(CR) - SUM(DR)` |
| Income | CR | `SUM(CR) - SUM(DR)` |

Period closing zeroes out income + expense accounts into a "Retained Earnings" equity account.

---

## Step 0: New Dependency — CSV Export

No new pip dependencies. CSV generation uses Python's built-in `csv` module with `io.StringIO`.

---

## Step 1: New Model — FiscalPeriod

**File**: `app/models/fiscal_period.py`

```python
import uuid
from datetime import datetime, timezone
from uuid import UUID

from sqlmodel import Field, SQLModel


class FiscalPeriod(SQLModel, table=True):
    __tablename__ = "fiscal_periods"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(max_length=255)
    start_date: datetime
    end_date: datetime
    is_closed: bool = Field(default=False)
    closed_at: datetime | None = Field(default=None)
    closed_by: uuid.UUID | None = Field(default=None, foreign_key="users.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_by: uuid.UUID = Field(foreign_key="users.id")
```

Enforced constraints (application-level):
- Period date ranges must not overlap (validated in create)
- `end_date` must be after `start_date`
- No new journal entries allowed with `entry_date` inside a closed period

Update `app/models/__init__.py` — add re-export.

---

## Step 2: New Alembic Migration

Run:
```
alembic revision --autogenerate -m "add fiscal_periods table"
alembic upgrade head
```

The migration creates the `fiscal_periods` table with columns as defined above.

---

## Step 3: Schemas — `app/schemas/reporting.py`

```python
from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class TrialBalanceRow(BaseModel):
    account_id: UUID
    account_name: str
    account_type: str
    total_dr: Decimal
    total_cr: Decimal
    balance: Decimal  # normal balance after DR/CR netting


class TrialBalanceResponse(BaseModel):
    start_date: datetime
    end_date: datetime
    rows: list[TrialBalanceRow]
    total_dr: Decimal
    total_cr: Decimal


class IncomeStatementRow(BaseModel):
    account_id: UUID
    account_name: str
    account_type: str
    amount: Decimal  # normal balance


class IncomeStatementResponse(BaseModel):
    start_date: datetime
    end_date: datetime
    income_rows: list[IncomeStatementRow]
    expense_rows: list[IncomeStatementRow]
    total_income: Decimal
    total_expense: Decimal
    net_income: Decimal


class BalanceSheetRow(BaseModel):
    account_id: UUID
    account_name: str
    account_type: str
    amount: Decimal  # normal balance


class BalanceSheetResponse(BaseModel):
    as_of_date: datetime
    asset_rows: list[BalanceSheetRow]
    liability_rows: list[BalanceSheetRow]
    equity_rows: list[BalanceSheetRow]
    total_assets: Decimal
    total_liabilities: Decimal
    total_equity: Decimal


class CashFlowRow(BaseModel):
    journal_entry_id: UUID
    entry_date: datetime
    description: str
    inflow: Decimal  # DR to cash account
    outflow: Decimal  # CR from cash account


class CashFlowResponse(BaseModel):
    start_date: datetime
    end_date: datetime
    rows: list[CashFlowRow]
    total_inflow: Decimal
    total_outflow: Decimal
    net_change: Decimal


class FiscalPeriodCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    start_date: datetime
    end_date: datetime


class FiscalPeriodResponse(BaseModel):
    id: UUID
    name: str
    start_date: datetime
    end_date: datetime
    is_closed: bool
    closed_at: Optional[datetime] = None
    closed_by: Optional[UUID] = None
    created_at: datetime
    created_by: UUID

    model_config = {"from_attributes": True}


class ClosePeriodResponse(BaseModel):
    period: FiscalPeriodResponse
    closing_entry_id: UUID  # the retained earnings JournalEntry
```

---

## Step 4: Reporting Service — `app/services/reporting_service.py`

### Core query approach

All reports follow the same pattern:
1. Filter `TransactionLine` records joined with `JournalEntry` where `entry_date` is in range
2. Join with `Account` to get type and name
3. Group by account, sum DR/CR
4. Compute normal balance

### trial_balance

```python
def trial_balance(db: Session, start_date: datetime, end_date: datetime) -> TrialBalanceResponse:
    """Return DR/CR sums per account for all entries in date range."""

def _get_account_balances(db: Session, start_date: datetime, end_date: datetime) -> list[dict]:
    """Shared helper: returns list of dicts with account_id, name, type, total_dr, total_cr."""
```

Implementation detail: Use SQLModel/SQLAlchemy query with `func.sum()`, `func.coalesce()`, and filtering by `JournalEntry.entry_date`. Join chain: `TransactionLine → JournalEntry → Account`.

### income_statement

```python
def income_statement(db: Session, start_date: datetime, end_date: datetime) -> IncomeStatementResponse:
    """Income accounts (type=income) → CR - DR = income. Expense accounts (type=expense) → DR - CR = expense."""
```

### balance_sheet

```python
def balance_sheet(db: Session, as_of_date: datetime) -> BalanceSheetResponse:
    """All transactions up to as_of_date. Asset = DR - CR, Liability/Equity = CR - DR."""
```

### cashflow

```python
def cashflow(db: Session, start_date: datetime, end_date: datetime) -> CashFlowResponse:
    """Filter transaction lines where account is of type=asset AND account_name contains 'Cash' or 'Bank'.
       DR → inflow, CR → outflow."""
```

### CSV export

```python
def to_csv(data: list[BaseModel], headers: list[str]) -> str:
    """Convert a list of Pydantic models to CSV string using csv.writer."""
```

---

## Step 5: Period Service — `app/services/period_service.py`

### create_period

```python
def create_period(db: Session, request: FiscalPeriodCreateRequest, user_id: UUID) -> FiscalPeriod:
    """Validate no overlap, end > start. Create period."""
```

Overlap check:
```python
existing = db.exec(
    select(FiscalPeriod).where(
        FiscalPeriod.start_date < request.end_date,
        FiscalPeriod.end_date > request.start_date,
    )
).first()
if existing:
    raise ConflictException(detail="Period overlaps with existing period")
```

### list_periods

```python
def list_periods(db: Session, skip=0, limit=100) -> list[FiscalPeriod]:
    """Order by start_date DESC."""
```

### close_period

```python
def close_period(db: Session, period_id: UUID, user_id: UUID) -> tuple[FiscalPeriod, JournalEntry]:
    """
    1. Load period, validate not already closed
    2. Run income statement for the period
    3. Find or create "Retained Earnings" equity account
    4. Create closing JournalEntry:
       - DR income accounts (total income) to zero them
       - CR expense accounts (total expense) to zero them
       - CR Retained Earnings (net_income) if net > 0
       - DR Retained Earnings (net_income) if net < 0
    5. Mark period as closed
    6. Return period and journal entry
    """
```

### reopen_period

```python
def reopen_period(db: Session, period_id: UUID, user_id: UUID) -> FiscalPeriod:
    """Reopen a closed period (creates an audit log entry)."""
```

### lock enforcement

```python
def assert_period_open(db: Session, entry_date: datetime) -> None:
    """Raise BadRequestException if entry_date falls in a closed period."""
```

This function gets called in:
- `execution_engine.execute_action` (before creating JE)
- `journal_entry_service.create_manual_journal_entry` (before creating JE)

---

## Step 6: Endpoints

### reports.py — prefix: `/reports`

| Method | Path | Auth | Query Params | Response | Status |
|--------|------|------|-------------|----------|--------|
| GET | /reports/trial-balance | get_current_user | start_date*, end_date*, format (csv\|json) | TrialBalanceResponse or CSV | 200 |
| GET | /reports/income-statement | get_current_user | start_date*, end_date*, format | IncomeStatementResponse or CSV | 200 |
| GET | /reports/balance-sheet | get_current_user | as_of_date*, format | BalanceSheetResponse or CSV | 200 |
| GET | /reports/cashflow | get_current_user | start_date*, end_date*, format | CashFlowResponse or CSV | 200 |

### periods.py — prefix: `/periods`

| Method | Path | Auth | Request | Response | Status |
|--------|------|------|---------|----------|--------|
| GET | /periods | get_current_user | — | list[FiscalPeriodResponse] | 200 |
| POST | /periods | require_admin | FiscalPeriodCreateRequest | FiscalPeriodResponse | 201 |
| POST | /periods/{id}/close | require_admin | — | ClosePeriodResponse | 200 |
| POST | /periods/{id}/reopen | require_admin | — | FiscalPeriodResponse | 200 |

---

## Step 7: Period Lock Enforcement Integration

Modify `execution_engine.execute_action` and `journal_entry_service.create_manual_journal_entry` to call `assert_period_open(db, je.entry_date)` before committing.

This requires adding the import and call in two service files.

---

## Step 8: Unit Tests

### 8.1 `test_reporting_service.py` (8 tests)

All use `db_session` with seeded accounts + journal entries.

| # | Test | Arrange | Act | Assert |
|---|------|---------|-----|--------|
| 1 | `test_trial_balance` | Create Cash(DR=100), Revenue(CR=100) | trial_balance(db, t1, t2) | 2 rows, Cash total_dr=100, Revenue total_cr=100, totals balanced |
| 2 | `test_trial_balance_empty_range` | No entries in date range | trial_balance(db, t1, t2) | 0 rows, totals=0 |
| 3 | `test_income_statement` | Revenue(CR=500), Expense(DR=200) | income_statement(db, t1, t2) | total_income=500, total_expense=200, net_income=300 |
| 4 | `test_income_statement_no_entries` | Empty range | income_statement(db, t1, t2) | totals=0, net=0 |
| 5 | `test_balance_sheet` | Cash(DR=1000), Loan(CR=400), Equity(CR=600) | balance_sheet(db, as_of) | total_assets=1000, total_liabilities=400, total_equity=600 |
| 6 | `test_cashflow` | Cash DR=500 (inflow), Cash CR=200 (outflow) | cashflow(db, t1, t2) | total_inflow=500, total_outflow=200, net=300 |
| 7 | `test_cashflow_no_cash_accounts` | Only non-cash accounts | cashflow(db, t1, t2) | totals=0 |
| 8 | `test_csv_export` | Create TrialBalanceResponse | to_csv(...) | Returns CSV string with headers |

### 8.2 `test_period_service.py` (6 tests)

| # | Test | Arrange | Act | Assert |
|---|------|---------|-----|--------|
| 1 | `test_create_period` | Valid date range | create_period(db, req, uid) | Period created, not closed |
| 2 | `test_create_period_overlap` | Existing period Jan 1–31 | create_period(db, Jan 15–Feb 15) | ConflictException |
| 3 | `test_create_period_invalid_dates` | end < start | create_period(db, req, uid) | ValidationException |
| 4 | `test_close_period` | Period with income/expense entries, "Retained Earnings" equity account exists | close_period(db, pid, uid) | Period closed, closing entry created |
| 5 | `test_close_period_already_closed` | Already closed | close_period(db, pid, uid) | BadRequestException |
| 6 | `test_reopen_period` | Closed period | reopen_period(db, pid, uid) | is_closed=False |

## Step 9: Integration Tests

### 9.1 `test_reports_api.py` (6 tests)

| # | Test | Arrange | Act | Assert |
|---|------|---------|-----|--------|
| 1 | `test_trial_balance_endpoint` | Execute action with DR=100/CR=100 | GET /v1/reports/trial-balance?start_date=...&end_date=... (auth) | 200, balanced |
| 2 | `test_income_statement_endpoint` | Seed revenue + expense | GET /v1/reports/income-statement (auth) | 200, net computed |
| 3 | `test_balance_sheet_endpoint` | Seed asset + liability + equity | GET /v1/reports/balance-sheet?as_of_date=... (auth) | 200, A = L + E |
| 4 | `test_cashflow_endpoint` | Seed cash transactions | GET /v1/reports/cashflow (auth) | 200, net computed |
| 5 | `test_report_csv_format` | Any report | GET /v1/reports/trial-balance?format=csv (auth) | 200, Content-Type text/csv |
| 6 | `test_report_no_auth` | No token | GET /v1/reports/trial-balance | 401 |

### 9.2 `test_periods_api.py` (6 tests)

| # | Test | Arrange | Act | Assert |
|---|------|---------|-----|--------|
| 1 | `test_create_period_admin` | Admin | POST /v1/periods (admin) | 201 |
| 2 | `test_create_period_standard_user` | Std user | POST /v1/periods (std) | 403 |
| 3 | `test_list_periods` | Create 2 periods | GET /v1/periods (auth) | 200, returns 2 |
| 4 | `test_close_period_admin` | Period with entries, Retained Earnings exists | POST /v1/periods/{id}/close (admin) | 200, closing entry created |
| 5 | `test_close_period_lock_enforcement` | After close, try to execute action in period | POST /v1/actions/{id}/execute | 400, "period is closed" |
| 6 | `test_reopen_period_admin` | Closed period | POST /v1/periods/{id}/reopen (admin) | 200, is_closed=false |

---

## Step 10: Implementation Order

```
 1. app/models/fiscal_period.py            — New SQLModel table
 2. app/models/__init__.py (update)        — Re-export FiscalPeriod
 3. alembic revision + upgrade             — Add fiscal_periods table
 4. app/schemas/reporting.py               — All response + request schemas
 5. app/services/reporting_service.py      — 4 report functions + CSV helper
 6. app/services/period_service.py         — CRUD + close + reopen + lock check
 7. tests/unit/test_reporting_service.py   — 8 unit tests
 8. tests/unit/test_period_service.py      — 6 unit tests
 9. app/api/v1/reports.py                  — 4 report endpoints
10. app/api/v1/periods.py                  — 4 period endpoints
11. app/api/v1/router.py (update)          — Add 2 routers
12. Update execution_engine + JE service   — Call assert_period_open
13. tests/integration/test_reports_api.py  — 6 integration tests
14. tests/integration/test_periods_api.py  — 6 integration tests
```

---

## Step 11: Acceptance Criteria

Phase 6 is complete when:

- ✅ `poetry run pytest -v` — all ~26 new tests pass (14 unit + 12 integration)
- ✅ `poetry run pytest --cov` — coverage >= 85%
- ✅ `GET /v1/reports/trial-balance` — correct DR/CR per account
- ✅ `GET /v1/reports/income-statement` — income - expense = net_income
- ✅ `GET /v1/reports/balance-sheet` — assets = liabilities + equity
- ✅ `GET /v1/reports/cashflow` — cash inflows and outflows
- ✅ `GET /v1/reports/*?format=csv` — returns CSV with proper headers
- ✅ `POST /v1/periods` (admin) — creates non-overlapping period
- ✅ `POST /v1/periods/{id}/close` (admin) — locks period, generates retained earnings entry
- ✅ `POST /v1/periods/{id}/reopen` (admin) — reopens
- ✅ Lock enforcement: no new entries in closed period
- ✅ All prior phases' tests still pass
