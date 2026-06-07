from sqlmodel import Session, select

from app.core.exceptions import ValidationException
from app.models.account import Account
from app.schemas.action import ActionDefinition

AMOUNT_EXPRESSION_PATTERN = __import__("app.schemas.action", fromlist=["AMOUNT_EXPRESSION_PATTERN"]).AMOUNT_EXPRESSION_PATTERN


def validate_entry_structure(definition: dict) -> None:
    if "entries" not in definition or not isinstance(definition["entries"], list):
        raise ValidationException(detail="Definition must contain an 'entries' array")

    entries = definition["entries"]
    if len(entries) < 2:
        raise ValidationException(detail="Definition must have at least 2 entries")

    dr_count = 0
    cr_count = 0
    dr_accounts: list[str] = []
    cr_accounts: list[str] = []

    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValidationException(detail=f"Entry {i} must be an object")

        entry_type = entry.get("type")
        account_name = entry.get("account_name")
        amount_expr = entry.get("amount_expression")

        if entry_type not in ("DR", "CR"):
            raise ValidationException(detail=f"Entry {i}: type must be 'DR' or 'CR'")
        if not account_name or not isinstance(account_name, str):
            raise ValidationException(detail=f"Entry {i}: account_name must be a non-empty string")
        if not amount_expr or not isinstance(amount_expr, str):
            raise ValidationException(detail=f"Entry {i}: amount_expression must be a non-empty string")

        if not AMOUNT_EXPRESSION_PATTERN.match(amount_expr):
            raise ValidationException(
                detail=f"Entry {i}: invalid amount expression '{amount_expr}'"
            )

        if entry_type == "DR":
            dr_count += 1
            dr_accounts.append(account_name)
        else:
            cr_count += 1
            cr_accounts.append(account_name)

    if dr_count == 0:
        raise ValidationException(detail="Definition must have at least one DR entry")
    if cr_count == 0:
        raise ValidationException(detail="Definition must have at least one CR entry")

    if len(dr_accounts) != len(set(dr_accounts)):
        raise ValidationException(detail="Duplicate account name on DR side")
    if len(cr_accounts) != len(set(cr_accounts)):
        raise ValidationException(detail="Duplicate account name on CR side")


def validate_definition(definition: ActionDefinition, db: Session) -> None:
    definition_dict = definition.model_dump()
    validate_entry_structure(definition_dict)

    account_names: set[str] = set()
    for entry in definition.entries:
        account_names.add(entry.account_name)

    for name in account_names:
        account = db.exec(select(Account).where(Account.name == name)).first()
        if not account:
            raise ValidationException(detail=f"Account '{name}' not found")
        if not account.is_active:
            raise ValidationException(detail=f"Account '{name}' is not active")
