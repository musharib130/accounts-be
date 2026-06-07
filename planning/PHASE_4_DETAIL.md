# Phase 4 — Actions: Definition & Versioning (Detailed Execution Plan)

## Step 0: Verify Dependencies

No new dependencies. All required: FastAPI, SQLModel, Pydantic, bcrypt, pyjwt.

---

## Step 1: Directory Structure

New files:
```
app/schemas/
  action.py                 — Pydantic schemas for action + version request/response
                             (includes ActionDefinition, EntryDefinition validators)

app/services/
  action_service.py         — Action CRUD + version lifecycle + definition DB validation
  definition_validator.py   — Pydantic-based definition_json validation (imported by service)

app/api/v1/
  actions.py                — 6 action + version endpoints

tests/unit/
  test_definition_validator.py   — 14 tests (Pydantic schema validation)
  test_action_service.py         — 12 tests (service layer)

tests/integration/
  test_actions_api.py            — 14 tests (API endpoints)
```

Updated files:
```
app/api/v1/router.py        — include actions router
```

---

## Step 2: Definition JSON Schema — Design Authority

This is the core data structure of Phase 4. All validations derive from this schema.

### Serialized in DB (ActionVersion.definition_json)

```json
{
  "entries": [
    {"type": "DR", "account_name": "Cash", "amount_expression": "input.amount"},
    {"type": "CR", "account_name": "Revenue", "amount_expression": "input.amount"}
  ]
}
```

### `amount_expression` patterns (validated by regex)

| Pattern | Example | Valid? |
|---------|---------|--------|
| `input.<field>` | `input.amount` | Yes |
| literal number | `100.00` | Yes |
| `input.<field> * <num>` | `input.rate * 2` | Yes |
| `input.<field> * <num>` | `input.hours * 50.00` | Yes |
| anything else | `foo`, `x * y`, `` | No |

### `account_name` rules

- Must match `Account.name` in the DB at time of version creation/activation
- Maximum 255 chars
- Case-sensitive matching

### Validation layers

| # | Validation | Where | When |
|---|-----------|-------|------|
| 1 | JSON structure: entries, types, amount format | Pydantic `EntryDefinition` + `ActionDefinition` | Request deserialization |
| 2 | At least 1 DR, at least 1 CR | Pydantic `ActionDefinition.model_validator` | Request deserialization |
| 3 | No duplicate account names per side | Pydantic `ActionDefinition.model_validator` | Request deserialization |
| 4 | All referenced accounts exist and are active | `action_service.validate_accounts_exist()` | Version creation + activation |
| 5 | DR amount == CR amount (balanced) | _Deferred to Phase 5 execution_ | N/A in Phase 4 |

---

## Step 3: Pydantic Schemas (`app/schemas/action.py`)

### Regex constant

```python
AMOUNT_EXPRESSION_PATTERN = re.compile(
    r"^input\.[a-zA-Z_][a-zA-Z0-9_]*$"
    r"|^\d+(\.\d+)?$"
    r"|^input\.[a-zA-Z_][a-zA-Z0-9_]*\s*\*\s*\d+(\.\d+)?$"
)
```

### EntryDefinition

```python
class EntryDefinition(BaseModel):
    type: Literal["DR", "CR"]
    account_name: str = Field(..., min_length=1, max_length=255)
    amount_expression: str = Field(..., min_length=1)

    @field_validator("amount_expression")
    @classmethod
    def validate_amount_expression(cls, v: str) -> str:
        if not AMOUNT_EXPRESSION_PATTERN.match(v):
            raise ValueError(
                "Amount expression must be 'input.<field>', a number, "
                "or 'input.<field> * <number>'"
            )
        return v
```

### ActionDefinition

```python
class ActionDefinition(BaseModel):
    entries: list[EntryDefinition] = Field(..., min_length=2)

    @model_validator(mode="after")
    def validate_entries(self) -> "ActionDefinition":
        dr_count = sum(1 for e in self.entries if e.type == "DR")
        cr_count = sum(1 for e in self.entries if e.type == "CR")
        if dr_count == 0:
            raise ValueError("Must have at least one DR entry")
        if cr_count == 0:
            raise ValueError("Must have at least one CR entry")
        dr_accounts = [e.account_name for e in self.entries if e.type == "DR"]
        cr_accounts = [e.account_name for e in self.entries if e.type == "CR"]
        if len(dr_accounts) != len(set(dr_accounts)):
            raise ValueError("Duplicate account name on DR side")
        if len(cr_accounts) != len(set(cr_accounts)):
            raise ValueError("Duplicate account name on CR side")
        return self
```

### ActionCreateRequest

```python
class ActionCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(None, max_length=1000)
    definition: ActionDefinition
```

### VersionCreateRequest

```python
class VersionCreateRequest(BaseModel):
    definition: ActionDefinition
```

### ActionVersionResponse

```python
class ActionVersionResponse(BaseModel):
    id: UUID
    action_id: UUID
    version_number: int
    definition_json: dict
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}
```

### ActionResponse

```python
class ActionResponse(BaseModel):
    id: UUID
    name: str
    description: str | None
    created_by: UUID
    active_version_id: UUID | None
    is_archived: bool
    versions: list[ActionVersionResponse] = []
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
```

---

## Step 4: Definition Validator Module (`app/services/definition_validator.py`)

This module exports a single function used by the action service:

```python
AMOUNT_EXPRESSION_PATTERN = re.compile(
    r"^(?:"
    r"input\.[a-zA-Z_][a-zA-Z0-9_]*"
    r"|\d+(?:\.\d+)?"
    r"|input\.[a-zA-Z_][a-zA-Z0-9_]*\s*\*\s*\d+(?:\.\d+)?"
    r")$"
)


def validate_amount_expression(expr: str) -> None:
    """Raise ValidationException if expression doesn't match allowed patterns."""


def validate_entry_structure(definition: dict) -> None:
    """
    Validate JSON structure of a parsed definition dict.
    Checks:
    - "entries" key exists, is list
    - Each entry has type, account_name, amount_expression
    - type is "DR" or "CR"
    - At least 1 DR, at least 1 CR
    - No duplicate account names per side
    - amount_expression matches pattern
    - Minimum 2 entries total
    Raises ValidationException (422) on any failure.
    """

def validate_definition(definition: dict, db: Session) -> None:
    """
    Full validation pipeline:
    1. validate_entry_structure(definition) — structural checks
    2. validate_accounts_exist(db, definition) — accounts are active and exist
    Raises ValidationException (422) on structure failure.
    """
```

---

## Step 5: Action Service (`app/services/action_service.py`)

### create_action

```python
def create_action(db: Session, request: ActionCreateRequest, user_id: UUID) -> Action:
    """
    1. Check name uniqueness — ConflictException (409) if taken
    2. Validate definition (structure + accounts) — ValidationException (422)
    3. Create Action record
    4. Create ActionVersion v1 (is_active=True)
    5. Set action.active_version_id = version.id
    6. Commit
    7. Return action with version
    """
```

### get_action

```python
def get_action(db: Session, action_id: UUID) -> Action:
    """Get action. Populate .versions with all versions ordered by version_number desc."""
```

### get_actions

```python
def get_actions(db: Session, include_archived: bool = False, skip: int = 0, limit: int = 100) -> list[Action]:
    """List actions. Exclude archived unless include_archived=True."""
```

### create_version

```python
def create_version(db: Session, action_id: UUID, definition: ActionDefinition) -> ActionVersion:
    """
    1. Verify action exists — NotFoundException (404)
    2. If action is archived — BadRequestException (400)
    3. Validate definition (structure + accounts)
    4. Find max existing version_number for this action_id
    5. Deactivate current active version (is_active=False)
    6. Create new version with version_number = max + 1, is_active=True
    7. Update action.active_version_id
    8. Commit, return new version
    """
```

### get_active_version

```python
def get_active_version(db: Session, action_id: UUID) -> ActionVersion:
    """
    1. Verify action exists — NotFoundException (404)
    2. Query version where action_id and is_active=True
    3. If not found — NotFoundException (404, detail="No active version")
    """
```

### activate_version

```python
def activate_version(db: Session, action_id: UUID, version_id: UUID) -> ActionVersion:
    """
    1. Verify action exists — NotFoundException (404)
    2. Verify version exists and belongs to action — NotFoundException (404)
    3. If version already active — return it (idempotent)
    4. Deactivate all versions for this action
    5. Activate target version
    6. Update action.active_version_id
    7. Commit, return activated version
    """
```

### validate_accounts_exist (helper)

```python
def validate_accounts_exist(db: Session, definition: ActionDefinition) -> None:
    """
    Extract all account_name values from entries.
    Query Account table for each name.
    Raise ValidationException (422) if:
    - Any account name doesn't exist
    - Any account is not active
    """
```

---

## Step 6: Endpoints (`app/api/v1/actions.py`)

### Router prefix: `/actions`

| Method | Path | Handler | Auth | Request Body | Response | Status |
|--------|------|---------|------|-------------|----------|--------|
| POST | /actions | `create_action_endpoint` | require_admin | ActionCreateRequest | ActionResponse | 201 |
| GET | /actions | `list_actions_endpoint` | get_current_user | — | list[ActionResponse] | 200 |
| GET | /actions/{action_id} | `get_action_endpoint` | get_current_user | — | ActionResponse | 200 |
| POST | /actions/{action_id}/versions | `create_version_endpoint` | require_admin | VersionCreateRequest | ActionVersionResponse | 201 |
| GET | /actions/{action_id}/versions/active | `get_active_version_endpoint` | get_current_user | — | ActionVersionResponse | 200 |
| PATCH | /actions/{action_id}/versions/{version_id}/activate | `activate_version_endpoint` | require_admin | — | ActionVersionResponse | 200 |

### GET /v1/actions query params

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| include_archived | bool | false | Include archived actions |
| skip | int | 0 | Pagination offset |
| limit | int | 100 | Max results (max 200) |

### Action population

`GET /v1/actions/{id}` returns the action with `versions` array populated (all versions, newest first).
`GET /v1/actions` returns actions without versions populated (empty `versions` array) to keep list responses small.

---

## Step 7: Unit Tests

### 7.1 `test_definition_validator.py` (14 tests)

All test the Pydantic schema directly — no DB needed.

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_valid_definition_two_entries` | 1 DR + 1 CR with valid literals | ActionDefinition(entries=[...]) | no exception |
| 2 | `test_valid_definition_multiple_entries` | 2 DR + 2 CR with valid expressions | ActionDefinition(entries=[...]) | no exception |
| 3 | `test_invalid_missing_entries` | entries=[] | ActionDefinition(entries=[]) | ValidationError |
| 4 | `test_invalid_single_entry` | 1 entry only | ActionDefinition(entries=[...]) | ValidationError |
| 5 | `test_invalid_no_dr` | 2 CR entries, no DR | ActionDefinition(entries=[...]) | ValidationError |
| 6 | `test_invalid_no_cr` | 2 DR entries, no CR | ActionDefinition(entries=[...]) | ValidationError |
| 7 | `test_invalid_duplicate_dr_account` | DR:Cash, DR:Cash, CR:Revenue | ActionDefinition(entries=[...]) | ValidationError |
| 8 | `test_invalid_duplicate_cr_account` | DR:Cash, CR:Revenue, CR:Revenue | ActionDefinition(entries=[...]) | ValidationError |
| 9 | `test_valid_amount_literal` | "100.00" | EntryDefinition(amount_expression="100.00") | no exception |
| 10 | `test_valid_amount_input_var` | "input.amount" | EntryDefinition(amount_expression="input.amount") | no exception |
| 11 | `test_valid_amount_multiplied` | "input.hours * 50" | EntryDefinition(amount_expression="input.hours * 50") | no exception |
| 12 | `test_invalid_amount_garbage` | "not-valid!" | EntryDefinition(amount_expression="not-valid!") | ValidationError |
| 13 | `test_invalid_amount_empty` | "" | EntryDefinition(amount_expression="") | ValidationError |
| 14 | `test_invalid_type` | type="WRONG" | EntryDefinition(type="WRONG", ...) | ValidationError |

### 7.2 `test_action_service.py` (12 tests)

All use `db_session` fixture.

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_create_action_with_initial_version` | Valid request | create_action(db, req, user_id) | Action.created, version.created, action.active_version_id == version.id, version.is_active == True |
| 2 | `test_create_action_duplicate_name` | Create action A | create_action(db, req with name=A.name, ...) | ConflictException |
| 3 | `test_create_action_invalid_definition` | Definition with no CR | create_action(db, req with invalid def) | ValidationException |
| 4 | `test_get_action_success` | Create action with 2 versions | get_action(db, id) | Returns action, action.versions has 2 entries |
| 5 | `test_get_action_not_found` | Random UUID | get_action(db, random) | NotFoundException |
| 6 | `test_get_actions_default` | Create 3 actions | get_actions(db) | Returns 3 |
| 7 | `test_get_actions_excludes_archived` | Create 2 active + 1 archived | get_actions(db) | Returns 2 |
| 8 | `test_create_version_auto_increment` | Action with v1 | create_version(db, action.id, new_def) | Returns v2, v2.is_active=True, old v1.is_active=False |
| 9 | `test_create_version_archived_action` | Archived action | create_version(db, archived_id, def) | BadRequestException |
| 10 | `test_get_active_version` | Action with v1 active | get_active_version(db, id) | Returns v1 |
| 11 | `test_activate_version` | Action v1 active, v2 inactive | activate_version(db, id, v2.id) | v2.is_active=True, v1.is_active=False |
| 12 | `test_activate_version_already_active` | v1 active, try activate v1 | activate_version(db, id, v1.id) | No-op, returns v1, no error |

---

## Step 8: Integration Tests (`tests/integration/test_actions_api.py`) — 14 tests

All use `async_client` + same helper pattern as Phase 3.

### Helper functions

```python
async def _register(async_client, suffix) -> dict
async def _login(async_client, username, password) -> dict
async def _auth_header(tokens) -> dict
def _create_admin_via_db(db_session, suffix) -> User
```

### Valid definition object for reuse

```python
VALID_DEFINITION = {
    "entries": [
        {"type": "DR", "account_name": "Cash", "amount_expression": "input.amount"},
        {"type": "CR", "account_name": "Revenue", "amount_expression": "input.amount"},
    ]
}
```

Create accounts `Cash` (ASSET) and `Revenue` (INCOME) before creating actions that reference them.

| # | Test Name | Arrange | Act | Assert |
|---|-----------|---------|-----|--------|
| 1 | `test_create_action_admin` | Create admin, create Cash+Revenue accounts, valid def | POST /v1/actions (admin auth) | 201, action has id/name, initial version in versions array, active_version_id set |
| 2 | `test_create_action_standard_user` | Std user | POST /v1/actions (std auth) | 403 |
| 3 | `test_create_action_no_auth` | No headers | POST /v1/actions | 401 |
| 4 | `test_create_action_duplicate_name` | Create Action A, same name again | POST /v1/actions (same name) | 409 |
| 5 | `test_create_action_invalid_definition` | No CR entries | POST /v1/actions (invalid def) | 422 |
| 6 | `test_create_action_nonexistent_account` | Def references "BogusAccount" that doesn't exist | POST /v1/actions | 422 |
| 7 | `test_list_actions` | Create 3 actions | GET /v1/actions (auth) | 200, list of 3 |
| 8 | `test_get_action_with_versions` | Action + 2 versions | GET /v1/actions/{id} (auth) | 200, action.versions has 2 entries, active_version set |
| 9 | `test_get_action_not_found` | Random UUID | GET /v1/actions/{random} (auth) | 404 |
| 10 | `test_create_version_admin` | Action with v1, create v2 | POST /v1/actions/{id}/versions (admin) | 201, v2 returned, v2.is_active=True |
| 11 | `test_create_version_standard_user` | Std user | POST /v1/actions/{id}/versions (std) | 403 |
| 12 | `test_get_active_version` | Action with v1 active | GET /v1/actions/{id}/versions/active (auth) | 200, v1 returned |
| 13 | `test_activate_version` | v1 active → activate v2 | PATCH /v1/actions/{id}/versions/{v2_id}/activate (admin) | 200, v2.is_active=True |
| 14 | `test_activate_version_standard_user` | Std user | PATCH .../activate (std) | 403 |

---

## Step 9: Implementation Order

```
 1. app/schemas/action.py                    — Definition schemas + update schemas/__init__.py
 2. app/services/definition_validator.py     — Validation helper for definition dicts
 3. app/services/action_service.py           — Action + version CRUD with DB validation
 4. tests/unit/test_definition_validator.py  — 14 unit tests (Pydantic validation)
 5. tests/unit/test_action_service.py        — 12 unit tests (service layer)
 6. app/api/v1/actions.py                    — 6 endpoint handlers
 7. app/api/v1/router.py (update)            — include actions router
 8. tests/integration/test_actions_api.py    — 14 integration tests
```

Each step depends on the prior.

---

## Step 10: Acceptance Criteria

Phase 4 is complete when:

- ✅ `poetry run pytest -v` — all ~40 new tests pass (26 unit + 14 integration)
- ✅ `poetry run pytest --cov` — coverage >= 85%
- ✅ `POST /v1/actions` (admin) — creates action + initial version, validates definition
- ✅ `POST /v1/actions` (standard user) — 403
- ✅ `POST /v1/actions` (no auth) — 401
- ✅ `POST /v1/actions` — duplicate name → 409, invalid definition → 422
- ✅ `GET /v1/actions` — lists actions, excludes archived by default
- ✅ `GET /v1/actions/{id}` — returns action with versions, 404 on missing
- ✅ `POST /v1/actions/{id}/versions` (admin) — auto-increments, sets active, deactivates old
- ✅ `GET /v1/actions/{id}/versions/active` — returns active version
- ✅ `PATCH /v1/actions/{id}/versions/{version_id}/activate` — switches active version
- ✅ Definition validation: ≥2 entries, ≥1 DR + ≥1 CR, no duplicate accounts per side
- ✅ Amount expression validation: `input.field`, literal, `input.field * N`
- ✅ Account existence validation: referenced accounts must exist and be active
- ✅ All prior phases' tests still pass
