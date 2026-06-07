import asyncio
import re
import time
from datetime import datetime, timezone
from uuid import UUID

from croniter import croniter
from sqlmodel import Session, select, desc

from app.core.exceptions import BadRequestException, NotFoundException, ValidationException
from app.models.action import Action
from app.models.action_log import ActionLog, LogStatus
from app.models.scheduled_action import ScheduleType, ScheduledAction
from app.schemas.scheduler import ScheduledActionCreateRequest, ScheduledActionUpdateRequest
from app.services.execution_engine import execute_action

INTERVAL_RE = re.compile(r"^(\d+)([smhd])$")
INTERVAL_MULTIPLIERS = {"s": 1, "m": 60, "h": 3600, "d": 86400}

SYSTEM_USER_ID = UUID("00000000-0000-0000-0000-000000000001")


def validate_cron(expression: str) -> bool:
    try:
        croniter(expression, datetime.now(timezone.utc))
        return True
    except (ValueError, KeyError):
        return False


def parse_interval(value: str) -> int:
    m = INTERVAL_RE.match(value)
    if not m:
        raise ValueError(f"Invalid interval format: '{value}'")
    num = int(m.group(1))
    unit = m.group(2)
    return num * INTERVAL_MULTIPLIERS[unit]


def create_scheduled_action(db: Session, request: ScheduledActionCreateRequest, user_id: UUID) -> ScheduledAction:
    action = db.get(Action, request.action_id)
    if not action:
        raise NotFoundException(detail="Action not found")

    if request.schedule_type == ScheduleType.CRON:
        if not validate_cron(request.schedule_value):
            raise ValidationException(detail=f"Invalid cron expression: '{request.schedule_value}'")
    elif request.schedule_type == ScheduleType.INTERVAL:
        try:
            parse_interval(request.schedule_value)
        except ValueError as e:
            raise ValidationException(detail=str(e))
    elif request.schedule_type == ScheduleType.ONE_TIME:
        if not request.start_date:
            raise ValidationException(detail="start_date is required for one_time schedules")
        if not request.end_date:
            raise ValidationException(detail="end_date is required for one_time schedules")

    schedule = ScheduledAction(
        action_id=request.action_id,
        schedule_type=request.schedule_type,
        schedule_value=request.schedule_value,
        input_payload=request.input_payload or {},
        is_active=request.is_active,
        start_date=request.start_date,
        end_date=request.end_date,
    )
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    return schedule


def update_scheduled_action(db: Session, schedule_id: UUID, request: ScheduledActionUpdateRequest) -> ScheduledAction:
    schedule = db.get(ScheduledAction, schedule_id)
    if not schedule:
        raise NotFoundException(detail="Scheduled action not found")

    update_data = request.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(schedule, field, value)
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    return schedule


def delete_scheduled_action(db: Session, schedule_id: UUID) -> None:
    schedule = db.get(ScheduledAction, schedule_id)
    if not schedule:
        raise NotFoundException(detail="Scheduled action not found")
    db.delete(schedule)
    db.commit()


def activate_schedule(db: Session, schedule_id: UUID) -> ScheduledAction:
    schedule = db.get(ScheduledAction, schedule_id)
    if not schedule:
        raise NotFoundException(detail="Scheduled action not found")
    schedule.is_active = True
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    return schedule


def deactivate_schedule(db: Session, schedule_id: UUID) -> ScheduledAction:
    schedule = db.get(ScheduledAction, schedule_id)
    if not schedule:
        raise NotFoundException(detail="Scheduled action not found")
    schedule.is_active = False
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    return schedule


def list_scheduled_actions(
    db: Session,
    include_inactive: bool = False,
    skip: int = 0,
    limit: int = 100,
) -> list[ScheduledAction]:
    query = select(ScheduledAction)
    if not include_inactive:
        query = query.where(ScheduledAction.is_active == True)
    query = query.offset(skip).limit(limit).order_by(ScheduledAction.created_at)
    return db.exec(query).all()


def is_due(db: Session, schedule: ScheduledAction, last_success_time: datetime | None) -> bool:
    now = datetime.now(timezone.utc)
    start = schedule.start_date.replace(tzinfo=timezone.utc) if schedule.start_date and schedule.start_date.tzinfo is None else schedule.start_date
    end = schedule.end_date.replace(tzinfo=timezone.utc) if schedule.end_date and schedule.end_date.tzinfo is None else schedule.end_date
    last = last_success_time.replace(tzinfo=timezone.utc) if last_success_time and last_success_time.tzinfo is None else last_success_time

    if start and now < start:
        return False
    if end and now > end:
        return False
    if not schedule.is_active:
        return False

    if schedule.schedule_type == ScheduleType.CRON:
        if not last:
            return True
        cron = croniter(schedule.schedule_value, last)
        next_time = cron.get_next(datetime)
        return now >= next_time

    elif schedule.schedule_type == ScheduleType.INTERVAL:
        interval_seconds = parse_interval(schedule.schedule_value)
        if not last:
            return True
        elapsed = (now - last).total_seconds()
        return elapsed >= interval_seconds

    elif schedule.schedule_type == ScheduleType.ONE_TIME:
        return last is None

    return False


def execute_schedule(db: Session, schedule: ScheduledAction) -> ActionLog | None:
    retries = 0
    last_error = None
    while retries < 3:
        try:
            je = execute_action(db, schedule.action_id, schedule.input_payload or {}, SYSTEM_USER_ID)
            log = db.exec(
                select(ActionLog).where(ActionLog.journal_entry_id == je.id)
            ).first()
            return log
        except Exception as e:
            last_error = str(e)
            retries += 1
            if retries < 3:
                time.sleep(10)

    schedule.is_active = False
    db.add(schedule)
    db.commit()

    log = ActionLog(
        action_id=schedule.action_id,
        action_version_id=None,
        triggered_by=SYSTEM_USER_ID,
        status=LogStatus.FAILURE,
        error_message=f"Scheduled execution failed after {retries} retries: {last_error}",
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


_processed_this_cycle: set[UUID] = set()


def tick_scheduler(db_session: Session | None = None):
    global _processed_this_cycle
    if db_session is None:
        from app.core.database import engine
        with Session(engine) as db:
            _tick_inner(db)
    else:
        _tick_inner(db_session)
    _processed_this_cycle.clear()


def _tick_inner(db: Session) -> None:
    global _processed_this_cycle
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
            execute_schedule(db, schedule)
            _processed_this_cycle.add(schedule.id)


_poll_task: asyncio.Task | None = None


async def run_scheduler_loop():
    while True:
        try:
            tick_scheduler()
        except Exception:
            pass
        await asyncio.sleep(60)
