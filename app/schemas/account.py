from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, field_validator

from app.models.account import AccountType


class AccountCreateRequest(BaseModel):
    name: str
    type: AccountType
    parent_id: Optional[UUID] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        if len(v) < 1:
            raise ValueError("Name must not be empty")
        if len(v) > 255:
            raise ValueError("Name must be at most 255 characters")
        return v


class AccountUpdateRequest(BaseModel):
    name: Optional[str] = None
    type: Optional[AccountType] = None
    parent_id: Optional[UUID] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        if len(v) < 1:
            raise ValueError("Name must not be empty")
        if len(v) > 255:
            raise ValueError("Name must be at most 255 characters")
        return v


class AccountChildResponse(BaseModel):
    id: UUID
    name: str
    type: AccountType
    is_active: bool

    model_config = {"from_attributes": True}


class AccountResponse(BaseModel):
    id: UUID
    name: str
    type: AccountType
    parent_id: Optional[UUID] = None
    is_active: bool
    children: list[AccountChildResponse] = []
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
