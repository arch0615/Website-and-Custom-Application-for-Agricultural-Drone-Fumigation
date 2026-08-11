"""Auth, organization and user schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.enums import UserRole, UserStatus
from app.schemas.common import Schema, Timestamped, normalize_email, validate_password


# --------------------------------------------------------------------- auth
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)
    remember_me: bool = False

    @field_validator("email", mode="before")
    @classmethod
    def _lower(cls, v: str) -> str:
        return normalize_email(v)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    csrf_token: str
    user: UserMe


class RefreshResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    csrf_token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def _lower(cls, v: str) -> str:
        return normalize_email(v)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str

    @field_validator("password")
    @classmethod
    def _strong(cls, v: str) -> str:
        return validate_password(v)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _strong(cls, v: str) -> str:
        return validate_password(v)


class AcceptInvitationRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str
    full_name: str | None = Field(default=None, max_length=200)

    @field_validator("password")
    @classmethod
    def _strong(cls, v: str) -> str:
        return validate_password(v)


class InvitationPreview(BaseModel):
    email: EmailStr
    full_name: str
    role: UserRole
    organization_name: str
    expires_at: datetime


# ------------------------------------------------------------- organization
class OrganizationBase(Schema):
    name: str = Field(min_length=2, max_length=200)
    tax_id: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=120)
    province: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str = Field(default="ES", max_length=2)


class OrganizationCreate(OrganizationBase):
    slug: str | None = Field(default=None, max_length=120)
    admin_email: EmailStr | None = None
    admin_name: str | None = None


class OrganizationUpdate(Schema):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    tax_id: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=120)
    province: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str | None = Field(default=None, max_length=2)
    logo_key: str | None = Field(default=None, max_length=500)
    timezone: str | None = Field(default=None, max_length=64)
    units: str | None = Field(default=None, max_length=16)
    job_code_prefix: str | None = Field(default=None, max_length=12)
    wind_speed_limit_ms: float | None = Field(default=None, ge=0, le=30)
    default_buffer_distance_m: float | None = Field(default=None, ge=0, le=500)


class OrganizationOut(OrganizationBase, Timestamped):
    id: uuid.UUID
    slug: str
    logo_key: str | None = None
    timezone: str
    units: str
    job_code_prefix: str
    wind_speed_limit_ms: float
    default_buffer_distance_m: float
    is_active: bool


# --------------------------------------------------------------------- user
class OperatorProfileIn(Schema):
    licence_number: str | None = Field(default=None, max_length=100)
    licence_expiry: date | None = None
    ropo_level: str | None = Field(default=None, max_length=50)
    uas_licence_number: str | None = Field(default=None, max_length=100)
    uas_licence_expiry: date | None = None
    authorized_drone_models: list[str] = Field(default_factory=list)
    notes: str | None = None


class OperatorProfileOut(OperatorProfileIn):
    id: uuid.UUID
    is_licence_valid: bool = True
    days_to_expiry: int | None = None


class UserBase(Schema):
    full_name: str = Field(min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=50)
    locale: str = Field(default="es", max_length=8)


class UserInvite(UserBase):
    email: EmailStr
    role: UserRole
    customer_id: uuid.UUID | None = None
    operator_profile: OperatorProfileIn | None = None

    @field_validator("email", mode="before")
    @classmethod
    def _lower(cls, v: str) -> str:
        return normalize_email(v)


class UserUpdate(Schema):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=50)
    locale: str | None = Field(default=None, max_length=8)
    role: UserRole | None = None
    status: UserStatus | None = None
    customer_id: uuid.UUID | None = None
    notify_email: bool | None = None
    notify_digest: bool | None = None
    operator_profile: OperatorProfileIn | None = None


class UserOut(UserBase, Timestamped):
    id: uuid.UUID
    email: EmailStr
    role: UserRole
    status: UserStatus
    organization_id: uuid.UUID | None = None
    customer_id: uuid.UUID | None = None
    is_email_verified: bool
    last_login_at: datetime | None = None
    avatar_key: str | None = None
    operator_profile: OperatorProfileOut | None = None


class UserMe(UserOut):
    permissions: list[str] = Field(default_factory=list)
    organization: OrganizationOut | None = None
    customer_name: str | None = None
    unread_notifications: int = 0


class NotificationOut(Schema):
    id: uuid.UUID
    kind: str
    title: str
    body: str | None = None
    link: str | None = None
    read_at: datetime | None = None
    created_at: datetime


class SavedViewIn(Schema):
    entity: str = Field(max_length=40)
    name: str = Field(max_length=120)
    params: dict = Field(default_factory=dict)
    is_default: bool = False


class SavedViewOut(SavedViewIn):
    id: uuid.UUID


class AuditLogOut(Schema):
    id: uuid.UUID
    action: str
    entity_type: str | None = None
    entity_id: uuid.UUID | None = None
    summary: str | None = None
    user_email: str | None = None
    ip_address: str | None = None
    created_at: datetime
