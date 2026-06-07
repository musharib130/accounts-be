from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.api.deps import get_current_user, get_db, require_admin
from app.models.user import User
from app.schemas.permission import GrantPermissionRequest, PermissionResponse
from app.services import permission_service

router = APIRouter(prefix="/permissions", tags=["permissions"])


@router.post("", response_model=PermissionResponse, status_code=201)
def grant_permission_endpoint(
    body: GrantPermissionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    perm = permission_service.grant_permission(db, body.user_id, body.action_id, current_user.id)
    return perm


@router.get("", response_model=list[PermissionResponse])
def list_permissions_endpoint(
    user_id: Optional[UUID] = Query(None),
    action_id: Optional[UUID] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return permission_service.list_permissions(
        db, user_id=user_id, action_id=action_id, skip=skip, limit=limit
    )


@router.delete("/{permission_id}", status_code=204)
def revoke_permission_endpoint(
    permission_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    permission_service.revoke_permission(db, permission_id)
