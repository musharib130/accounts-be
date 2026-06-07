from sqlmodel import Session, select

from app.core.exceptions import ConflictException, ForbiddenException, UnauthorizedException
from app.models.user import User, UserRole
from app.schemas.auth import RegisterRequest, LoginRequest
from app.services.password_service import hash_password, verify_password
from app.services.token_service import create_access_token, create_refresh_token, decode_token


def register(db: Session, request: RegisterRequest) -> User:
    existing_email = db.exec(select(User).where(User.email == request.email)).first()
    if existing_email:
        raise ConflictException(detail="Email already registered")

    existing_username = db.exec(select(User).where(User.username == request.username)).first()
    if existing_username:
        raise ConflictException(detail="Username already taken")

    user = User(
        email=request.email,
        username=request.username,
        hashed_password=hash_password(request.password),
        full_name=request.full_name,
        role=UserRole.STANDARD_USER,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def login(db: Session, request: LoginRequest) -> tuple[str, str]:
    user = db.exec(select(User).where(User.username == request.username)).first()
    if not user:
        raise UnauthorizedException(detail="Invalid credentials")

    if not verify_password(request.password, user.hashed_password):
        raise UnauthorizedException(detail="Invalid credentials")

    if not user.is_active:
        raise ForbiddenException(detail="Account is deactivated")

    access_token = create_access_token(user.id, user.role.value)
    refresh_token = create_refresh_token(user.id)
    return access_token, refresh_token


def refresh_token_service(db: Session, refresh_token_str: str) -> tuple[str, str]:
    try:
        payload = decode_token(refresh_token_str)
    except ValueError:
        raise UnauthorizedException(detail="Invalid refresh token")

    if payload.get("type") != "refresh":
        raise UnauthorizedException(detail="Invalid refresh token")

    user_id_str = payload.get("sub")
    if not user_id_str:
        raise UnauthorizedException(detail="Invalid refresh token")

    import uuid
    try:
        user_id = uuid.UUID(user_id_str)
    except ValueError:
        raise UnauthorizedException(detail="Invalid refresh token")

    user = db.get(User, user_id)
    if not user:
        raise UnauthorizedException(detail="Invalid refresh token")

    if not user.is_active:
        raise ForbiddenException(detail="Account is deactivated")

    access_token = create_access_token(user.id, user.role.value)
    refresh_token = create_refresh_token(user.id)
    return access_token, refresh_token
