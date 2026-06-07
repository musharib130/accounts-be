from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.api.deps import get_current_user, get_db, require_admin
from app.models.user import User
from app.schemas.scheduler import (
    ScheduledActionCreateRequest,
    ScheduledActionResponse,
    ScheduledActionUpdateRequest,
)
from app.services import scheduler_service

router = APIRouter(prefix="/scheduled-actions", tags=["scheduled-actions"])


@router.post("", response_model=ScheduledActionResponse, status_code=201)
def create_scheduled_action_endpoint(
    body: ScheduledActionCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return scheduler_service.create_scheduled_action(db, body, current_user.id)


@router.get("", response_model=list[ScheduledActionResponse])
def list_scheduled_actions_endpoint(
    include_inactive: bool = Query(False),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return scheduler_service.list_scheduled_actions(
        db, include_inactive=include_inactive, skip=skip, limit=limit
    )


@router.patch("/{schedule_id}", response_model=ScheduledActionResponse)
def update_scheduled_action_endpoint(
    schedule_id: UUID,
    body: ScheduledActionUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return scheduler_service.update_scheduled_action(db, schedule_id, body)


@router.delete("/{schedule_id}", status_code=204)
def delete_scheduled_action_endpoint(
    schedule_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    scheduler_service.delete_scheduled_action(db, schedule_id)


@router.patch("/{schedule_id}/activate", response_model=ScheduledActionResponse)
def activate_schedule_endpoint(
    schedule_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return scheduler_service.activate_schedule(db, schedule_id)


@router.patch("/{schedule_id}/deactivate", response_model=ScheduledActionResponse)
def deactivate_schedule_endpoint(
    schedule_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return scheduler_service.deactivate_schedule(db, schedule_id)
