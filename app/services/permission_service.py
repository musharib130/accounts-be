from uuid import UUID

from sqlmodel import Session, select

from app.core.exceptions import ConflictException, NotFoundException
from app.models.action import Action
from app.models.user import User, UserRole
from app.models.user_action_permission import UserActionPermission


def check_permission(db: Session, user_id: UUID, action_id: UUID) -> bool:
    user = db.get(User, user_id)
    if not user:
        return False
    if user.role == UserRole.ADMIN:
        return True
    perm = db.exec(
        select(UserActionPermission).where(
            UserActionPermission.user_id == user_id,
            UserActionPermission.action_id == action_id,
            UserActionPermission.is_active == True,
        )
    ).first()
    return perm is not None


def grant_permission(db: Session, user_id: UUID, action_id: UUID, granted_by: UUID) -> UserActionPermission:
    user = db.get(User, user_id)
    if not user:
        raise NotFoundException(detail="User not found")
    action = db.get(Action, action_id)
    if not action:
        raise NotFoundException(detail="Action not found")

    existing = db.exec(
        select(UserActionPermission).where(
            UserActionPermission.user_id == user_id,
            UserActionPermission.action_id == action_id,
        )
    ).first()
    if existing and existing.is_active:
        raise ConflictException(detail="Permission already granted")
    if existing and not existing.is_active:
        existing.is_active = True
        existing.granted_by = granted_by
        db.add(existing)
        db.commit()
        db.refresh(existing)
        return existing

    perm = UserActionPermission(
        user_id=user_id,
        action_id=action_id,
        granted_by=granted_by,
    )
    db.add(perm)
    db.commit()
    db.refresh(perm)
    return perm


def revoke_permission(db: Session, permission_id: UUID) -> None:
    perm = db.get(UserActionPermission, permission_id)
    if not perm:
        raise NotFoundException(detail="Permission not found")
    if not perm.is_active:
        raise ConflictException(detail="Permission already revoked")
    perm.is_active = False
    db.add(perm)
    db.commit()


def list_permissions(
    db: Session,
    user_id: UUID | None = None,
    action_id: UUID | None = None,
    skip: int = 0,
    limit: int = 100,
) -> list[UserActionPermission]:
    query = select(UserActionPermission)
    if user_id:
        query = query.where(UserActionPermission.user_id == user_id)
    if action_id:
        query = query.where(UserActionPermission.action_id == action_id)
    query = query.offset(skip).limit(limit).order_by(UserActionPermission.created_at)
    return db.exec(query).all()
