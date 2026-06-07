import re
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

AMOUNT_EXPRESSION_PATTERN = re.compile(
    r"^(?:"
    r"input\.[a-zA-Z_][a-zA-Z0-9_]*"
    r"|\d+(?:\.\d+)?"
    r"|input\.[a-zA-Z_][a-zA-Z0-9_]*\s*\*\s*\d+(?:\.\d+)?"
    r")$"
)


class EntryDefinition(BaseModel):
    type: Literal["DR", "CR"]
    account_name: str = Field(..., min_length=1, max_length=255)
    amount_expression: str = Field(..., min_length=1)

    @field_validator("amount_expression")
    @classmethod
    def validate_amount_expression(cls, v: str) -> str:
        if not AMOUNT_EXPRESSION_PATTERN.match(v):
            raise ValueError(
                "Amount expression must be 'input.<field>', a number, "
                "or 'input.<field> * <number>'"
            )
        return v


class ActionDefinition(BaseModel):
    entries: list[EntryDefinition] = Field(..., min_length=2)

    @model_validator(mode="after")
    def validate_entries(self) -> "ActionDefinition":
        dr_count = sum(1 for e in self.entries if e.type == "DR")
        cr_count = sum(1 for e in self.entries if e.type == "CR")
        if dr_count == 0:
            raise ValueError("Must have at least one DR entry")
        if cr_count == 0:
            raise ValueError("Must have at least one CR entry")
        dr_accounts = [e.account_name for e in self.entries if e.type == "DR"]
        cr_accounts = [e.account_name for e in self.entries if e.type == "CR"]
        if len(dr_accounts) != len(set(dr_accounts)):
            raise ValueError("Duplicate account name on DR side")
        if len(cr_accounts) != len(set(cr_accounts)):
            raise ValueError("Duplicate account name on CR side")
        return self


class ActionCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    definition: ActionDefinition


class VersionCreateRequest(BaseModel):
    definition: ActionDefinition


class ActionVersionResponse(BaseModel):
    id: UUID
    action_id: UUID
    version_number: int
    definition_json: dict
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ActionResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str] = None
    created_by: UUID
    active_version_id: Optional[UUID] = None
    is_archived: bool
    versions: list[ActionVersionResponse] = []
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
