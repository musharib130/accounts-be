# Phase 3 — Chart of Accounts (Detailed Execution Plan)

## Step 0: Verify Dependencies

No new dependencies. All already present: FastAPI, SQLModel, Pydantic, bcrypt, pyjwt.

---

## Step 1: Directory Structure

New files only:
```
app/services/
  account_service.py        — account CRUD + hierarchy validation

app/schemas/
  account.py                — Pydantic request/response schemas

app/api/v1/
  accounts.py               — account endpoints

tests/unit/
  test_account_service.py   — 18 unit tests

tests/integration/
  test_accounts_api.py      — 20 integration tests
```

Updated files:
```
app/api/v1/router.py        — include accounts router
```

---

## Step 2: Request/Response Schemas (`app/schemas/account.py`)

```python
from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, field_validator

from app.models.account import AccountType


class AccountCreateRequest(BaseModel):
    name: str                              # max_length=255, min_length=1
    type: AccountType
    parent_id: Optional[UUID] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if len(v) < 1:
            raise ValueError("Name must not be empty")
        if len(v) > 255:
            raise ValueError("Name must be at most 255 characters")
        return v


class AccountUpdateRequest(BaseModel):
    name: Optional[str] = None             # max_length=255, min_length=1
    type: Optional[AccountType] = None
    parent_id: Optional[UUID] = None       # send explicit null to clear parent

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        if len(v) < 1:
            raise ValueError("Name must not be empty")
        if len(v) > 255:
            raise ValueError("Name must be at most 255 characters")
        return v


class AccountChildResponse(BaseModel):
    id: UUID
    name: str
    type: AccountType
    is_active: bool


class AccountResponse(BaseModel):
    id: UUID
    name: str
    type: AccountType
    parent_id: Optional[UUID] = None
    is_active: bool
    children: list[AccountChildResponse] = []
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
```

---

## Step 3: Account Service (`app/services/account_service.py`)

### Validation helpers

```python
def _check_circular_reference(db: Session, account_id: UUID, proposed_parent_id: UUID) -> bool:
    """Walk parent chain from proposed_parent_id up to root.
    If account_id appears in the chain, adding proposed_parent_id would create a cycle.
    Returns True if cycle detected."""

def _get_account_with_children(db: Session, account_id: UUID) -> Account | None:
    """Get account and populate children relationship."""

def _validate_parent_exists(db: Session, parent_id: UUID | None) -> None:
    """Raise NotFoundException if parent_id refers to non-existent account."""
```

### Service functions

```python
def create_account(
    db: Session,
    request: AccountCreateRequest,
    created_by: UUID,  # from current_user.id
) -> Account:
    """Create a new account.
    - Check name uniqueness (ConflictException 409 on duplicate)
    - Validate parent exists (NotFoundException 404 if parent_id specified but not found)
    - Check circular reference (BadRequestException 400 if cycle detected)
    - Set created_by if the model is updated in Phase 3+ (not currently in model)
    """
    # 1. Check name uniqueness
    existing = db.exec(select(Account).where(Account.name == request.name)).first()
    if existing:
        raise ConflictException(detail="Account name already exists")

    # 2. Validate parent exists
    if request.parent_id:
        parent = db.get(Account, request.parent_id)
        if not parent:
            raise NotFoundException(detail="Parent account not found")

    # 3. Create account
    account = Account(
        name=request.name,
        type=request.type,
        parent_id=request.parent_id,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def get_account(db: Session, account_id: UUID) -> Account:
    """Get single account with children list populated.
    Raise NotFoundException if not found."""
    account = db.get(Account, account_id)
    if not account:
        raise NotFoundException(detail="Account not found")
    return account


def get_accounts(
    db: Session,
    account_type: AccountType | None = None,
    include_inactive: bool = False,
    skip: int = 0,
    limit: int = 100,
) -> list[Account]:
    """List accounts with optional filters.
    - type: filter by AccountType enum value
    - include_inactive: if False (default), only return is_active=True
    - skip/limit: pagination
    Only returns root accounts (parent_id IS NULL) — children are nested under their parent."""
    query = select(Account)

    if account_type:
        query = query.where(Account.type == account_type)

    if not include_inactive:
        query = query.where(Account.is_active == True)

    query = query.offset(skip).limit(limit).order_by(Account.name)
    return db.exec(query).all()


def get_account_children(db: Session, account_id: UUID) -> list[Account]:
    """Get direct children of an account."""
    parent = db.get(Account, account_id)
    if not parent:
        raise NotFoundException(detail="Account not found")

    # Query children via parent_id FK
    children = db.exec(
        select(Account).where(Account.parent_id == account_id).order_by(Account.name)
    ).all()
    return children


def update_account(
    db: Session,
    account_id: UUID,
    request: AccountUpdateRequest,
) -> Account:
    """Update account fields.
    - Check name uniqueness if name changed (ConflictException 409)
    - Validate parent exists if parent_id changed (NotFoundException 404)
    - Check circular reference (BadRequestException 400)
    """
    account = db.get(Account, account_id)
    if not account:
        raise NotFoundException(detail="Account not found")

    # Name uniqueness check
    if request.name is not None and request.name != account.name:
        existing = db.exec(select(Account).where(Account.name == request.name)).first()
        if existing:
            raise ConflictException(detail="Account name already exists")
        account.name = request.name

    # Type update
    if request.type is not None:
        account.type = request.type

    # Parent update
    if "parent_id" in request.model_fields_set:
        if request.parent_id is not None:
            # Validate parent exists
            parent = db.get(Account, request.parent_id)
            if not parent:
                raise NotFoundException(detail="Parent account not found")
            # Circular reference check
            if _check_circular_reference(db, account_id, request.parent_id):
                raise BadRequestException(detail="Circular parent reference detected")
        account.parent_id = request.parent_id

    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def deactivate_account(db: Session, account_id: UUID) -> Account:
    """Deactivate an account.
    - Raise BadRequestException 400 if already inactive
    - Raise NotFoundException 404 if not found"""
    account = db.get(Account, account_id)
    if not account:
        raise NotFoundException(detail="Account not found")
    if not account.is_active:
        raise BadRequestException(detail="Account is already inactive")
    account.is_active = False
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def activate_account(db: Session, account_id: UUID) -> Account:
    """Reactivate an account.
    - Raise BadRequestException 400 if already active
    - Raise NotFoundException 404 if not found"""
    account = db.get(Account, account_id)
    if not account:
        raise NotFoundException(detail="Account not found")
    if account.is_active:
        raise BadRequestException(detail="Account is already active")
    account.is_active = True
    db.add(account)
    db.commit()
    db.refresh(account)
    return account
```

### Circular Reference Detection Algorithm

```
_check_circular_reference(db, account_id, proposed_parent_id):
    current = proposed_parent_id
    visited = set()
    while current is not None:
        if current == account_id:
            return True  # cycle detected
        if current in visited:
            return False  # should never happen in acyclic graph
        visited.add(current)
        acct = db.get(Account, current)
        current = acct.parent_id if acct else None
    return False  # reached root, no cycle
```

---

## Step 4: API Endpoints (`app/api/v1/accounts.py`)

### Router prefix: `/accounts`

| Method | Path | Handler | Auth | Request Schema | Response Schema | Status |
|--------|------|---------|------|----------------|-----------------|--------|
| POST | /accounts | `create_account_endpoint` | require_admin | AccountCreateRequest | AccountResponse | 201 |
| GET | /accounts | `list_accounts_endpoint` | get_current_user | — | list[AccountResponse] | 200 |
| GET | /accounts/{account_id} | `get_account_endpoint` | get_current_user | — | AccountResponse | 200 |
| PATCH | /accounts/{account_id} | `update_account_endpoint` | require_admin | AccountUpdateRequest | AccountResponse | 200 |
| PATCH | /accounts/{account_id}/deactivate | `deactivate_account_endpoint` | require_admin | — | AccountResponse | 200 |
| PATCH | /accounts/{account_id}/activate | `activate_account_endpoint` | require_admin | — | AccountResponse | 200 |

### GET /v1/accounts query params

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| type | AccountType | None | Filter by account type |
| include_inactive | bool | False | Include deactivated accounts |
| skip | int | 0 | Pagination offset |
| limit | int | 100 | Pagination limit (max 200) |

### GET /v1/accounts/{account_id} response

Returns account with `children` array populated with direct child accounts.

---

## Step 5: Unit Tests (`tests/unit/test_account_service.py`) — 18 tests

All tests use `db_session` fixture for isolated DB per test.

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_create_account_success` | body=valid | create_account(db, request) | returns Account with id, correct name/type/parent_id |
| 2 | `test_create_account_duplicate_name` | Create account A, then try same name | create_account(db, same_name_request) | raises ConflictException |
| 3 | `test_create_account_with_valid_parent` | Create parent, then child with parent_id | create_account(db, child_request) | child.parent_id == parent.id |
| 4 | `test_create_account_invalid_parent` | parent_id=non-existent UUID | create_account(db, request) | raises NotFoundException |
| 5 | `test_create_account_circular_parent` | account A, try A.parent_id = A.id | create_account(db, request) | raises BadRequestException |
| 6 | `test_get_account_success` | Create account A | get_account(db, A.id) | returns Account with id==A.id, name==A.name |
| 7 | `test_get_account_not_found` | random UUID | get_account(db, random_uuid) | raises NotFoundException |
| 8 | `test_get_accounts_default` | Create 3 active accounts | get_accounts(db) | returns all 3 |
| 9 | `test_get_accounts_excludes_inactive` | Create 2 active + 1 inactive | get_accounts(db) | returns only 2 active |
| 10 | `test_get_accounts_include_inactive` | Create 2 active + 1 inactive | get_accounts(db, include_inactive=True) | returns all 3 |
| 11 | `test_get_accounts_filter_by_type` | Create 1 ASSET + 1 LIABILITY | get_accounts(db, account_type=AccountType.ASSET) | returns 1 ASSET |
| 12 | `test_get_accounts_pagination` | Create 5 accounts | get_accounts(db, skip=2, limit=2) | returns 2 |
| 13 | `test_update_account_name` | Create account A | update_account with new name | returns account with updated name |
| 14 | `test_update_account_duplicate_name` | Create A + B, try B.name = A.name | update_account(db, B.id, name=A.name) | raises ConflictException |
| 15 | `test_update_account_parent` | Create A(parent), B(child) | update_account B.parent_id = A.id | B.parent_id == A.id |
| 16 | `test_update_account_circular_parent` | Create A, B, set B.parent = A, then A.parent = B | update_account(db, A.id, parent_id=B.id) | raises BadRequestException |
| 17 | `test_deactivate_account` | Active account | deactivate_account | is_active == False |
| 18 | `test_activate_account` | Inactive account | activate_account | is_active == True |

---

## Step 6: Integration Tests (`tests/integration/test_accounts_api.py`) — 20 tests

All tests use `async_client` and the auth fixtures:

### Helper functions

```python
async def register_user(async_client, suffix) -> dict  # registers standard user
async def login_user(async_client, username) -> dict     # returns tokens dict
async def auth_header(tokens: dict) -> dict              # {"Authorization": "Bearer ..."}
async def create_admin_via_db(db_session, suffix) -> User  # creates admin directly in DB
```

### Tests

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_create_account_admin` | Create admin, login | POST /v1/accounts (admin auth) | 201, returns account with id/name/type |
| 2 | `test_create_account_standard_user` | Register standard user, login | POST /v1/accounts (std auth) | 403, code="forbidden" |
| 3 | `test_create_account_no_auth` | No headers | POST /v1/accounts | 401 |
| 4 | `test_create_account_duplicate_name` | Create account A, then same name again | POST /v1/accounts (same name, admin) | 409, code="conflict" |
| 5 | `test_create_account_invalid_type` | type="invalid" | POST /v1/accounts (admin) | 422 |
| 6 | `test_create_account_valid_parent` | Create parent, then child | POST /v1/accounts (child, admin) | 201, child.parent_id == parent.id |
| 7 | `test_create_account_nonexistent_parent` | parent_id=random UUID | POST /v1/accounts (admin) | 404 |
| 8 | `test_list_accounts` | Create 3 accounts | GET /v1/accounts (auth) | 200, list contains 3 |
| 9 | `test_list_accounts_filter_by_type` | Create 1 ASSET + 1 LIABILITY | GET /v1/accounts?type=asset (auth) | 200, returns only asset |
| 10 | `test_list_accounts_excludes_inactive` | Create 2 active + 1 deactivated | GET /v1/accounts (auth) | 200, returns only 2 active |
| 11 | `test_list_accounts_include_inactive` | Create 2 active + 1 deactivated | GET /v1/accounts?include_inactive=true (auth) | 200, returns all 3 |
| 12 | `test_get_account_with_children` | Create parent + 2 children | GET /v1/accounts/{parent_id} (auth) | 200, children array has 2 entries |
| 13 | `test_get_account_not_found` | random UUID | GET /v1/accounts/{random_id} (auth) | 404 |
| 14 | `test_update_account_admin` | Create account A | PATCH /v1/accounts/{A.id} (admin, name="NewName") | 200, account.name == "NewName" |
| 15 | `test_update_account_standard_user` | Create account A + standard user | PATCH /v1/accounts/{A.id} (std auth) | 403 |
| 16 | `test_update_account_duplicate_name` | Create A + B, try B.name = A.name | PATCH /v1/accounts/{B.id} (admin, name=A.name) | 409 |
| 17 | `test_update_account_circular_parent` | Create A, B. Set B.parent=A. Then A.parent=B | PATCH /v1/accounts/{A.id} (admin, parent_id=B.id) | 400 |
| 18 | `test_deactivate_account_admin` | Create account A | PATCH /v1/accounts/{A.id}/deactivate (admin) | 200, account.is_active == False |
| 19 | `test_deactivate_already_inactive` | Deactivate account A, then again | PATCH /v1/accounts/{A.id}/deactivate (admin) | 400 |
| 20 | `test_activate_account_admin` | Deactivate A, then activate | PATCH /v1/accounts/{A.id}/activate (admin) | 200, account.is_active == True |

---

## Step 7: Implementation Order

```
 1. app/schemas/account.py              — Pydantic schemas
 2. app/services/account_service.py     — account CRUD + validations
 3. tests/unit/test_account_service.py  — 18 unit tests
 4. app/api/v1/accounts.py              — 6 endpoints
 5. app/api/v1/router.py (update)       — include accounts router
 6. tests/integration/test_accounts_api.py — 20 integration tests
```

Each step depends on the prior.

---

## Step 8: Acceptance Criteria

Phase 3 is complete when:

- ✅ `poetry run pytest -v` — all ~38 new tests pass (18 unit + 20 integration)
- ✅ `poetry run pytest --cov` — coverage >= 85%
- ✅ `POST /v1/accounts` (admin) — creates account, enforces name uniqueness, validates parent
- ✅ `POST /v1/accounts` (standard user) — 403
- ✅ `GET /v1/accounts` — lists accounts, filters by type/include_inactive/skip/limit
- ✅ `GET /v1/accounts/{id}` — returns account with children, 404 on missing
- ✅ `PATCH /v1/accounts/{id}` (admin) — updates name/type/parent, detects cycles, enforces uniqueness
- ✅ `PATCH /v1/accounts/{id}` (standard user) — 403
- ✅ `PATCH /v1/accounts/{id}/deactivate` (admin) — deactivates, prevents double deactivation
- ✅ `PATCH /v1/accounts/{id}/activate` (admin) — reactivates, prevents double activation
- ✅ `GET /v1/accounts/{id}` without auth — 401
- ✅ All existing Phase 1 + Phase 2 tests still pass
