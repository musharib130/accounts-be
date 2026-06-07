import uuid
from typing import Optional

from sqlmodel import Session, select

from app.core.exceptions import BadRequestException, ConflictException, ForbiddenException, NotFoundException
from app.models.user import User
from app.schemas.auth import UpdateUserRequest, ChangePasswordRequest
from app.services.password_service import hash_password, verify_password


def get_user_by_id(db: Session, user_id: uuid.UUID) -> Optional[User]:
    return db.get(User, user_id)


def get_user_by_username(db: Session, username: str) -> Optional[User]:
    return db.exec(select(User).where(User.username == username)).first()


def get_user_by_email(db: Session, email: str) -> Optional[User]:
    return db.exec(select(User).where(User.email == email)).first()


def get_users(db: Session, skip: int = 0, limit: int = 100) -> list[User]:
    return db.exec(select(User).offset(skip).limit(limit)).all()


def update_user(db: Session, user_id: uuid.UUID, request: UpdateUserRequest) -> User:
    user = db.get(User, user_id)
    if not user:
        raise NotFoundException(detail="User not found")

    if request.email is not None and request.email != user.email:
        existing = db.exec(select(User).where(User.email == request.email)).first()
        if existing:
            raise ConflictException(detail="Email already taken")
        user.email = request.email

    if request.username is not None and request.username != user.username:
        existing = db.exec(select(User).where(User.username == request.username)).first()
        if existing:
            raise ConflictException(detail="Username already taken")
        user.username = request.username

    if request.full_name is not None:
        user.full_name = request.full_name

    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def change_password(
    db: Session,
    user_id: uuid.UUID,
    request: ChangePasswordRequest,
) -> None:
    user = db.get(User, user_id)
    if not user:
        raise NotFoundException(detail="User not found")

    if not verify_password(request.current_password, user.hashed_password):
        raise BadRequestException(detail="Current password is incorrect")

    user.hashed_password = hash_password(request.new_password)
    db.add(user)
    db.commit()


def deactivate_user(db: Session, user_id: uuid.UUID, current_user_id: uuid.UUID) -> User:
    if user_id == current_user_id:
        raise BadRequestException(detail="Cannot deactivate yourself")

    user = db.get(User, user_id)
    if not user:
        raise NotFoundException(detail="User not found")

    user.is_active = False
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def reactivate_user(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if not user:
        raise NotFoundException(detail="User not found")

    if user.is_active:
        raise BadRequestException(detail="User is already active")

    user.is_active = True
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
