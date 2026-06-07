# Phase 7 — Scheduler Engine (Detailed Execution Plan)

## Step 0: New Dependency

Add `croniter` for cron expression validation and next-occurrence calculation:
```
poetry add croniter
```

---

## Step 1: Design Decisions

### Schedule execution model

The scheduler uses an **asyncio background task** (not APScheduler) that polls every 60 seconds. This avoids external process dependencies and keeps the architecture simple for an embedded API.

### Schedule types and evaluation

| Type | schedule_value | Evaluation |
|------|---------------|------------|
| `cron` | Standard 5-field cron (`0 9 * * 1`) | Check if current time falls in a window starting at the last cron tick |
| `interval` | `1h`, `30m`, `7d` (number + unit) | Check if `(now - last_execution) >= interval_seconds` |
| `one_time` | Not used (set via start_date/end_date) | Check if `start_date <= now <= end_date` and no SUCCESS ActionLog exists |

### Last-execution tracking

No new model fields. The scheduler queries `ActionLog` for the most recent execution of the schedule's action:

```
last_log = db.exec(
    select(ActionLog)
    .where(ActionLog.action_id == scheduled_action.action_id)
    .where(ActionLog.status == LogStatus.SUCCESS)
    .order_by(desc(ActionLog.created_at))
    .limit(1)
).first()
```

For idempotency: each poll cycle records the `last_checked_at` run ID to prevent re-evaluation of the same schedule within the same poll cycle. Implemented as an in-memory `set[UUID]` of schedule IDs processed in the current cycle.

### Retry logic

If an action execution fails (raises exception), the scheduler:
1. Logs failure to `ActionLog` with `status=FAILURE` and `error_message`
2. Retries up to 3 times with 10-second delay between attempts
3. After 3 failures, marks the schedule as inactive (auto-deactivate)

### Poll loop lifecycle

The background task starts on application startup (via FastAPI `lifespan` event) and is cancelled on shutdown. The lifespan handler from `app/main.py` is updated.

---

## Step 2: Schemas — `app/schemas/scheduler.py`

```python
from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ScheduledActionCreateRequest(BaseModel):
    action_id: UUID
    schedule_type: str = Field(..., pattern="^(cron|interval|one_time)$")
    schedule_value: str = Field(..., min_length=1, max_length=255)
    input_payload: Optional[dict] = Field(default={})
    is_active: bool = Field(default=True)
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class ScheduledActionUpdateRequest(BaseModel):
    schedule_value: Optional[str] = Field(None, max_length=255)
    input_payload: Optional[dict] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class ScheduledActionResponse(BaseModel):
    id: UUID
    action_id: UUID
    schedule_type: str
    schedule_value: str
    input_payload: dict
    is_active: bool
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
```

---

## Step 3: Scheduler Service — `app/services/scheduler_service.py`

### Cron validation

```python
from croniter import croniter

def validate_cron(expression: str) -> bool:
    try:
        croniter(expression, datetime.now(timezone.utc))
        return True
    except (ValueError, KeyError):
        return False
```

### Interval parsing

```python
INTERVAL_RE = re.compile(r"^(\d+)([smhd])$")

def parse_interval(value: str) -> int:
    """Parse interval string like '30m', '1h', '7d' into seconds."""
    m = INTERVAL_RE.match(value)
    if not m:
        raise ValueError("Invalid interval format")
    num = int(m.group(1))
    unit = m.group(2)
    multipliers = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    return num * multipliers[unit]
```

### Schedule CRUD

```python
def create_scheduled_action(db, request, user_id) -> ScheduledAction:
    """Validate:
    - action_id exists
    - schedule_type is valid
    - if cron: validate expression via croniter
    - if interval: validate format via parse_interval
    - if one_time: require start_date and end_date
    """

def update_scheduled_action(db, schedule_id, request) -> ScheduledAction:
    """Partial update: schedule_value, input_payload, start_date, end_date."""

def delete_scheduled_action(db, schedule_id):
    """Hard delete from DB."""

def activate_schedule(db, schedule_id) -> ScheduledAction:
    """Set is_active = True."""

def deactivate_schedule(db, schedule_id) -> ScheduledAction:
    """Set is_active = False."""

def list_scheduled_actions(db, include_inactive=False, skip=0, limit=100) -> list[ScheduledAction]:
    """List with optional inactive filter."""
```

### Schedule evaluation

```python
def is_due(db: Session, schedule: ScheduledAction, last_success: datetime | None) -> bool:
    """Determine if a schedule is due to fire now."""
    now = datetime.now(timezone.utc)
    if schedule.start_date and now < schedule.start_date:
        return False
    if schedule.end_date and now > schedule.end_date:
        return False
    if not schedule.is_active:
        return False

    if schedule.schedule_type == ScheduleType.CRON:
        if not last_success:
            return True  # Never executed → due
        cron = croniter(schedule.schedule_value, last_success)
        next_time = cron.get_next(datetime)
        return now >= next_time

    elif schedule.schedule_type == ScheduleType.INTERVAL:
        interval_seconds = parse_interval(schedule.schedule_value)
        if not last_success:
            return True
        elapsed = (now - last_success).total_seconds()
        return elapsed >= interval_seconds

    elif schedule.schedule_type == ScheduleType.ONE_TIME:
        return last_success is None

    return False
```

### Execute due schedule

```python
def execute_schedule(db: Session, schedule: ScheduledAction, user_id: UUID) -> ActionLog | None:
    """Execute the schedule's action with its input_payload.
       On failure: retry up to 3 times. After 3 failures, deactivate.
       Returns the ActionLog."""
    retries = 0
    last_error = None
    while retries < 3:
        try:
            je = execute_action(db, schedule.action_id, schedule.input_payload, user_id)
            # Find the success log
            return db.exec(
                select(ActionLog)
                .where(ActionLog.journal_entry_id == je.id)
            ).first()
        except Exception as e:
            last_error = str(e)
            retries += 1
            time.sleep(10)

    # All retries failed
    schedule.is_active = False
    db.add(schedule)
    db.commit()

    # If we got here, log the failure
    log = ActionLog(
        action_id=schedule.action_id,
        action_version_id=None,
        triggered_by=user_id,
        status=LogStatus.FAILURE,
        error_message=f"Scheduled execution failed after {retries} retries: {last_error}",
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log
```

### Background poll loop

```python
_poll_task: asyncio.Task | None = None
_processed_this_cycle: set[UUID] = set()

async def run_scheduler_loop(app_state):
    """Background loop that polls every 60 seconds."""
    while True:
        try:
            _tick()
        except Exception:
            pass
        await asyncio.sleep(60)

def _tick():
    """Single poll cycle — query due schedules and execute them."""
    global _processed_this_cycle
    with next(get_db()) as db:
        schedules = list_scheduled_actions(db, include_inactive=False)
        for schedule in schedules:
            if schedule.id in _processed_this_cycle:
                continue
            last_log = db.exec(
                select(ActionLog)
                .where(ActionLog.action_id == schedule.action_id)
                .where(ActionLog.status == LogStatus.SUCCESS)
                .order_by(desc(ActionLog.created_at))
                .limit(1)
            ).first()
            last_success_time = last_log.created_at if last_log else None
            if is_due(db, schedule, last_success_time):
                execute_schedule(db, schedule, SYSTEM_USER_ID)
                _processed_this_cycle.add(schedule.id)
    _processed_this_cycle.clear()
```

---

## Step 4: Background task lifecycle

Update `app/main.py` lifespan handler to start/stop the scheduler loop:

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(run_scheduler_loop())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
```

---

## Step 5: System user

The scheduler needs a user_id to pass to `execute_action`. Create a deterministic system user (not in the DB, just a constant UUID):

```python
# app/core/config.py or app/core/constants.py
SYSTEM_USER_ID = UUID("00000000-0000-0000-0000-000000000001")
```

The scheduler uses this UUID as the `triggered_by` in ActionLog. This user does not need to exist in the `users` table (the FK is not enforced if using SQLite with `PRAGMA foreign_keys = OFF`, but the test config has foreign keys enabled).

To avoid FK issues: create the system user in the database during the initial migration or as part of the application startup. For simplicity, modify `app/core/database.py` to ensure the system user exists on first run, or use `created_by` values that exist.

Actually, to avoid complexity: I'll create the system user at startup in `main.py` if it doesn't exist.

---

## Step 6: Endpoints

### `app/api/v1/scheduled_actions.py` — prefix: `/scheduled-actions`

| Method | Path | Auth | Request | Response | Status |
|--------|------|------|---------|----------|--------|
| POST | /scheduled-actions | require_admin | ScheduledActionCreateRequest | ScheduledActionResponse | 201 |
| GET | /scheduled-actions | get_current_user | — | list[ScheduledActionResponse] | 200 |
| PATCH | /scheduled-actions/{id} | require_admin | ScheduledActionUpdateRequest | ScheduledActionResponse | 200 |
| DELETE | /scheduled-actions/{id} | require_admin | — | — | 204 |
| PATCH | /scheduled-actions/{id}/activate | require_admin | — | ScheduledActionResponse | 200 |
| PATCH | /scheduled-actions/{id}/deactivate | require_admin | — | ScheduledActionResponse | 200 |

---

## Step 7: Unit Tests — `tests/unit/test_scheduler_service.py` (10 tests)

| # | Test | What |
|---|------|------|
| 1 | `test_validate_cron_valid` | Valid cron `0 9 * * 1` → True |
| 2 | `test_validate_cron_invalid` | `bad` → False |
| 3 | `test_parse_interval_minutes` | `30m` → 1800 |
| 4 | `test_parse_interval_hours` | `2h` → 7200 |
| 5 | `test_parse_interval_days` | `7d` → 604800 |
| 6 | `test_parse_interval_invalid` | `abc` → ValueError |
| 7 | `test_create_cron_schedule` | Valid cron → created |
| 8 | `test_create_cron_schedule_invalid_expr` | Bad cron → 422 |
| 9 | `test_is_due_never_executed` | Cron schedule, no last_success → True |
| 10 | `test_is_due_recently_executed` | Cron schedule, last_success 1 min ago, cron due in 1 hour → False |

---

## Step 8: Integration Tests — `tests/integration/test_scheduler_api.py` (8 tests)

| # | Test | What |
|---|------|------|
| 1 | `test_create_schedule_admin` | Create cron schedule → 201 |
| 2 | `test_create_schedule_standard_user` | Std user → 403 |
| 3 | `test_create_schedule_invalid_cron` | `bad cron` → 422 |
| 4 | `test_list_schedules` | Create 3 → GET returns 3 |
| 5 | `test_activate_deactivate` | Deactivate → GET shows inactive; activate → active |
| 6 | `test_delete_schedule` | DELETE → 404 on subsequent GET |
| 7 | `test_update_schedule` | PATCH schedule_value → GET returns updated |
| 8 | `test_schedule_execution_via_tick` | Create interval schedule for 1s, call _tick, verify ActionLog created |

---

## Step 9: Implementation Order

```
 1. poetry add croniter
 2. app/schemas/scheduler.py
 3. app/services/scheduler_service.py
 4. tests/unit/test_scheduler_service.py (10 tests)
 5. app/api/v1/scheduled_actions.py
 6. app/api/v1/router.py (update)
 7. tests/integration/test_scheduler_api.py (8 tests)
 8. app/main.py (update lifespan for background loop)
```

---

## Step 10: Acceptance Criteria

Phase 7 is complete when:

- ✅ `poetry run pytest -v` — all ~18 new tests pass (10 unit + 8 integration)
- ✅ `poetry run pytest --cov` — coverage >= 85%
- ✅ `POST /v1/scheduled-actions` (admin) — creates schedule with cron/interval/one_time validation
- ✅ `GET /v1/scheduled-actions` — paginated list
- ✅ `PATCH /v1/scheduled-actions/{id}` — update schedule properties
- ✅ `PATCH /v1/scheduled-actions/{id}/activate|deactivate` — toggle active state
- ✅ `DELETE /v1/scheduled-actions/{id}` — hard delete
- ✅ `_tick()` function evaluates due schedules and executes them
- ✅ Failed executions retry up to 3 times, then auto-deactivate
- ✅ Background loop runs on startup via lifespan
- ✅ All prior phases' tests still pass
