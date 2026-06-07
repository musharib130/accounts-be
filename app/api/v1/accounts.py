from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.api.deps import get_current_user, get_db, require_admin
from app.models.user import User
from app.schemas.account import AccountChildResponse, AccountCreateRequest, AccountResponse, AccountUpdateRequest
from app.services import account_service

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.post("", response_model=AccountResponse, status_code=201)
def create_account_endpoint(
    body: AccountCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    account = account_service.create_account(db, body, current_user.id)
    return AccountResponse.model_validate(account, from_attributes=True)


@router.get("", response_model=list[AccountResponse])
def list_accounts_endpoint(
    type: str | None = Query(None, alias="type"),
    include_inactive: bool = Query(False),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.models.account import AccountType

    account_type = AccountType(type) if type else None
    accounts = account_service.get_accounts(
        db, account_type=account_type, include_inactive=include_inactive, skip=skip, limit=limit
    )
    return [AccountResponse.model_validate(a, from_attributes=True) for a in accounts]


@router.get("/{account_id}", response_model=AccountResponse)
def get_account_endpoint(
    account_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    account = account_service.get_account(db, account_id)
    children = account_service.get_account_children(db, account_id)
    result = AccountResponse.model_validate(account, from_attributes=True)
    result.children = [AccountChildResponse.model_validate(c, from_attributes=True) for c in children]
    return result


@router.patch("/{account_id}", response_model=AccountResponse)
def update_account_endpoint(
    account_id: UUID,
    body: AccountUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    account = account_service.update_account(db, account_id, body)
    return AccountResponse.model_validate(account, from_attributes=True)


@router.patch("/{account_id}/deactivate", response_model=AccountResponse)
def deactivate_account_endpoint(
    account_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    account = account_service.deactivate_account(db, account_id)
    return AccountResponse.model_validate(account, from_attributes=True)


@router.patch("/{account_id}/activate", response_model=AccountResponse)
def activate_account_endpoint(
    account_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    account = account_service.activate_account(db, account_id)
    return AccountResponse.model_validate(account, from_attributes=True)
