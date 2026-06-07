import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import router as v1_router
from app.core.config import settings
from app.core.exceptions import AppException


async def app_exception_handler(request: Request, exc: AppException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "type": "about:blank",
            "title": exc.detail,
            "status": exc.status_code,
            "detail": exc.detail,
            "instance": str(request.url.path),
            "code": exc.code,
        },
    )


async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "type": "about:blank",
            "title": exc.detail,
            "status": exc.status_code,
            "detail": exc.detail,
            "instance": str(request.url.path),
            "code": "not_found" if exc.status_code == 404 else "http_error",
        },
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "type": "about:blank",
            "title": "Validation Error",
            "status": 422,
            "detail": jsonable_encoder(exc.errors()),
            "instance": str(request.url.path),
            "code": "validation_error",
        },
    )


async def generic_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "type": "about:blank",
            "title": "Internal Server Error",
            "status": 500,
            "detail": "An unexpected error occurred",
            "instance": str(request.url.path),
            "code": "internal_error",
        },
    )


@asynccontextmanager
async def lifespan(application: FastAPI):
    from app.core.database import engine
    from app.models.user import User, UserRole
    from app.services.password_service import hash_password
    from app.services.scheduler_service import run_scheduler_loop, SYSTEM_USER_ID
    from sqlmodel import Session, select

    with Session(engine) as db:
        existing = db.get(User, SYSTEM_USER_ID)
        if not existing:
            system_user = User(
                id=SYSTEM_USER_ID,
                email="system@accounts.local",
                username="system",
                hashed_password=hash_password("SYSTEM_NO_LOGIN"),
                full_name="System",
                role=UserRole.ADMIN,
                is_active=True,
            )
            existing_logins = db.exec(
                select(User).where(User.username == "system")
            ).first()
            if not existing_logins:
                db.add(system_user)
                db.commit()

        admin = db.exec(select(User).where(User.role == UserRole.ADMIN).where(User.username != "system")).first()
        if not admin:
            default_admin = User(
                email=settings.DEFAULT_ADMIN_EMAIL,
                username="admin",
                hashed_password=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
                full_name="Default Admin",
                role=UserRole.ADMIN,
            )
            db.add(default_admin)
            db.commit()

        from app.models.account import Account as AccountModel
        existing_re = db.exec(
            select(AccountModel).where(AccountModel.name == "Retained Earnings")
        ).first()
        if not existing_re:
            from app.models.account import AccountType
            re_account = AccountModel(
                name="Retained Earnings",
                type=AccountType.EQUITY,
                created_by=SYSTEM_USER_ID,
            )
            db.add(re_account)
            db.commit()

    task = asyncio.create_task(run_scheduler_loop())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    debug=False,
    lifespan=lifespan,
    exception_handlers={
        AppException: app_exception_handler,
        HTTPException: http_exception_handler,
        RequestValidationError: validation_exception_handler,
        Exception: generic_exception_handler,
    },
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(v1_router, prefix=settings.API_V1_PREFIX)
