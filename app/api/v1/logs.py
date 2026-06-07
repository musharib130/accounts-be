from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.execution import ActionLogResponse
from app.services import action_log_service

router = APIRouter(prefix="/logs", tags=["logs"])


@router.get("", response_model=list[ActionLogResponse])
def list_logs_endpoint(
    action_id: UUID | None = Query(None),
    triggered_by: UUID | None = Query(None),
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    logs = action_log_service.get_action_logs(
        db,
        action_id=action_id,
        triggered_by=triggered_by,
        date_from=date_from,
        date_to=date_to,
        skip=skip,
        limit=limit,
    )
    return [ActionLogResponse.model_validate(l, from_attributes=True) for l in logs]


@router.get("/{log_id}", response_model=ActionLogResponse)
def get_log_endpoint(
    log_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    log = action_log_service.get_action_log(db, log_id)
    return ActionLogResponse.model_validate(log, from_attributes=True)
