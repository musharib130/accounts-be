from uuid import UUID

from sqlmodel import Session, select

from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.account import Account, AccountType


def _check_circular_reference(db: Session, account_id: UUID, proposed_parent_id: UUID) -> bool:
    current = proposed_parent_id
    visited: set[UUID] = set()
    while current is not None:
        if current == account_id:
            return True
        if current in visited:
            return False
        visited.add(current)
        acct = db.get(Account, current)
        current = acct.parent_id if acct else None
    return False


def create_account(db: Session, request, created_by: UUID) -> Account:
    existing = db.exec(select(Account).where(Account.name == request.name)).first()
    if existing:
        raise ConflictException(detail="Account name already exists")

    if request.parent_id:
        parent = db.get(Account, request.parent_id)
        if not parent:
            raise NotFoundException(detail="Parent account not found")

    account = Account(
        name=request.name,
        type=request.type,
        parent_id=request.parent_id,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def get_account(db: Session, account_id: UUID) -> Account:
    account = db.get(Account, account_id)
    if not account:
        raise NotFoundException(detail="Account not found")
    return account


def get_accounts(
    db: Session,
    account_type: AccountType | None = None,
    include_inactive: bool = False,
    skip: int = 0,
    limit: int = 100,
) -> list[Account]:
    query = select(Account)

    if account_type:
        query = query.where(Account.type == account_type)

    if not include_inactive:
        query = query.where(Account.is_active == True)

    query = query.offset(skip).limit(limit).order_by(Account.name)
    return db.exec(query).all()


def get_account_children(db: Session, account_id: UUID) -> list[Account]:
    parent = db.get(Account, account_id)
    if not parent:
        raise NotFoundException(detail="Account not found")

    children = db.exec(
        select(Account).where(Account.parent_id == account_id).order_by(Account.name)
    ).all()
    return children


def update_account(db: Session, account_id: UUID, request) -> Account:
    account = db.get(Account, account_id)
    if not account:
        raise NotFoundException(detail="Account not found")

    if request.name is not None and request.name != account.name:
        existing = db.exec(select(Account).where(Account.name == request.name)).first()
        if existing:
            raise ConflictException(detail="Account name already exists")
        account.name = request.name

    if request.type is not None:
        account.type = request.type

    if "parent_id" in request.model_fields_set:
        if request.parent_id is not None:
            parent = db.get(Account, request.parent_id)
            if not parent:
                raise NotFoundException(detail="Parent account not found")
            if _check_circular_reference(db, account_id, request.parent_id):
                raise BadRequestException(detail="Circular parent reference detected")
        account.parent_id = request.parent_id

    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def deactivate_account(db: Session, account_id: UUID) -> Account:
    account = db.get(Account, account_id)
    if not account:
        raise NotFoundException(detail="Account not found")
    if not account.is_active:
        raise BadRequestException(detail="Account is already inactive")
    account.is_active = False
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def activate_account(db: Session, account_id: UUID) -> Account:
    account = db.get(Account, account_id)
    if not account:
        raise NotFoundException(detail="Account not found")
    if account.is_active:
        raise BadRequestException(detail="Account is already active")
    account.is_active = True
    db.add(account)
    db.commit()
    db.refresh(account)
    return account
