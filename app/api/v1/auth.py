from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.api.deps import get_db
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=201, response_model=UserResponse)
def register_user(request: RegisterRequest, db: Session = Depends(get_db)):
    user = auth_service.register(db, request)
    return user


@router.post("/login", response_model=TokenResponse)
def login_user(request: LoginRequest, db: Session = Depends(get_db)):
    access_token, refresh_token = auth_service.login(db, request)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
def refresh_user_token(request: RefreshRequest, db: Session = Depends(get_db)):
    access_token, refresh_token = auth_service.refresh_token_service(
        db, request.refresh_token
    )
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)
