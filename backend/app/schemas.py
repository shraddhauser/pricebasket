"""Pydantic request/response models. Validation rules live here.

Response models never include password or password_hash.
"""
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import UserRole, VendorStatus


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Auth ----------


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Name must be at least 2 characters")
        return v

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.lower()


class VendorRegisterIn(RegisterIn):
    store_name: str = Field(min_length=2, max_length=150)
    phone: str = Field(pattern=r"^[6-9]\d{9}$", description="10-digit Indian mobile number")
    gstin: str | None = Field(default=None, pattern=r"^[0-9A-Z]{15}$", description="Optional 15-character GSTIN")


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole


class VendorBrief(ORMModel):
    id: int
    store_name: str
    status: VendorStatus
    commission_rate: Decimal


class UserOut(ORMModel):
    id: int
    name: str
    email: str
    role: UserRole
    is_active: bool
    created_at: datetime
    vendor: VendorBrief | None = None
