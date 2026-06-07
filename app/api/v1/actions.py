from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.api.deps import get_current_user, get_db, require_admin
from app.models.user import User
from app.schemas.action import (
    ActionCreateRequest,
    ActionResponse,
    ActionVersionResponse,
    VersionCreateRequest,
)
from app.services import action_service

router = APIRouter(prefix="/actions", tags=["actions"])


@router.post("", response_model=ActionResponse, status_code=201)
def create_action_endpoint(
    body: ActionCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    action = action_service.create_action(db, body, current_user.id)
    return _build_action_response(db, action)


@router.get("", response_model=list[ActionResponse])
def list_actions_endpoint(
    include_archived: bool = Query(False),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    actions = action_service.get_actions(db, include_archived=include_archived, skip=skip, limit=limit)
    return [ActionResponse.model_validate(a, from_attributes=True) for a in actions]


@router.get("/{action_id}", response_model=ActionResponse)
def get_action_endpoint(
    action_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    action = action_service.get_action(db, action_id)
    return _build_action_response(db, action)


@router.post("/{action_id}/versions", response_model=ActionVersionResponse, status_code=201)
def create_version_endpoint(
    action_id: UUID,
    body: VersionCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    version = action_service.create_version(db, action_id, body)
    return version


@router.get("/{action_id}/versions/active", response_model=ActionVersionResponse)
def get_active_version_endpoint(
    action_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    version = action_service.get_active_version(db, action_id)
    return version


@router.patch("/{action_id}/archive", response_model=ActionResponse)
def archive_action_endpoint(
    action_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    action = action_service.archive_action(db, action_id)
    return _build_action_response(db, action)


@router.patch("/{action_id}/restore", response_model=ActionResponse)
def restore_action_endpoint(
    action_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    action = action_service.restore_action(db, action_id)
    return _build_action_response(db, action)


@router.patch("/{action_id}/versions/{version_id}/activate", response_model=ActionVersionResponse)
def activate_version_endpoint(
    action_id: UUID,
    version_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    version = action_service.activate_version(db, action_id, version_id)
    return version


def _build_action_response(db: Session, action) -> ActionResponse:
    result = ActionResponse.model_validate(action, from_attributes=True)
    from sqlmodel import select, desc
    from app.models.action_version import ActionVersion

    versions = db.exec(
        select(ActionVersion)
        .where(ActionVersion.action_id == action.id)
        .order_by(desc(ActionVersion.version_number))
    ).all()
    result.versions = [ActionVersionResponse.model_validate(v, from_attributes=True) for v in versions]
    return result
