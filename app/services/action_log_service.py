from datetime import datetime
from uuid import UUID

from sqlmodel import Session, select, desc

from app.core.exceptions import NotFoundException
from app.models.action_log import ActionLog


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
