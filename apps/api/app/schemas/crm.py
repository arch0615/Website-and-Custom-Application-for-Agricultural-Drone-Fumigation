"""Customer and lead schemas, including the public quote form payload."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.models.enums import ContactMethod, LeadStatus, ServiceType
from app.schemas.common import Schema, Timestamped, normalize_email


# ----------------------------------------------------------------- customer
class CustomerBase(Schema):
    name: str = Field(min_length=2, max_length=200)
    code: str | None = Field(default=None, max_length=40)
    tax_id: str | None = Field(default=None, max_length=50)
    contact_name: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=255)
    municipality: str | None = Field(default=None, max_length=120)
    province: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=20)
    notes: str | None = None


class CustomerCreate(CustomerBase):
    pass


class CustomerUpdate(Schema):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    code: str | None = Field(default=None, max_length=40)
    tax_id: str | None = Field(default=None, max_length=50)
    contact_name: str | None = Field(default=None, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=255)
    municipality: str | None = Field(default=None, max_length=120)
    province: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=20)
    notes: str | None = None
    is_active: bool | None = None


class CustomerOut(CustomerBase, Timestamped):
    id: uuid.UUID
    organization_id: uuid.UUID
    is_active: bool
    parcel_count: int = 0
    total_area_ha: float = 0.0
    open_job_count: int = 0


# --------------------------------------------------------------------- lead
class PublicLeadCreate(BaseModel):
    """The multi-step quote form as submitted by the public website."""

    # Step 1
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=50)
    preferred_contact: ContactMethod = ContactMethod.EMAIL

    # Step 2
    municipality: str | None = Field(default=None, max_length=120)
    province: str | None = Field(default=None, max_length=120)
    crop_type: str | None = Field(default=None, max_length=120)
    approx_hectares: float | None = Field(default=None, ge=0, le=100_000)

    # Step 3
    service_type: ServiceType | None = None
    desired_start: date | None = None
    desired_end: date | None = None
    message: str | None = Field(default=None, max_length=4000)
    attachment_key: str | None = Field(default=None, max_length=500)

    # Step 4 — GDPR
    consent_privacy: bool
    consent_marketing: bool = False

    # Anti-spam
    website: str | None = Field(default=None, max_length=200)  # honeypot: must stay empty
    turnstile_token: str | None = None
    utm_source: str | None = Field(default=None, max_length=120)
    utm_campaign: str | None = Field(default=None, max_length=120)

    @field_validator("email", mode="before")
    @classmethod
    def _lower(cls, v: str) -> str:
        return normalize_email(v)

    @field_validator("consent_privacy")
    @classmethod
    def _must_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Debe aceptar la política de privacidad para continuar.")
        return v

    @model_validator(mode="after")
    def _dates_ordered(self) -> PublicLeadCreate:
        if self.desired_start and self.desired_end and self.desired_end < self.desired_start:
            raise ValueError("La fecha final no puede ser anterior a la inicial.")
        return self

    @model_validator(mode="after")
    def _contactable(self) -> PublicLeadCreate:
        if (
            self.preferred_contact in (ContactMethod.PHONE, ContactMethod.WHATSAPP)
            and not self.phone
        ):
            raise ValueError("Indique un teléfono para el método de contacto elegido.")
        return self


class PublicLeadResponse(BaseModel):
    reference_code: str
    message: str = "Hemos recibido su solicitud. Le contactaremos en menos de 48 horas."


class LeadUpdate(Schema):
    status: LeadStatus | None = None
    assigned_to_id: uuid.UUID | None = None
    lost_reason: str | None = Field(default=None, max_length=255)
    crop_type: str | None = Field(default=None, max_length=120)
    approx_hectares: float | None = Field(default=None, ge=0)
    service_type: ServiceType | None = None
    municipality: str | None = Field(default=None, max_length=120)
    province: str | None = Field(default=None, max_length=120)


class LeadNoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class LeadNoteOut(Schema):
    id: uuid.UUID
    body: str
    author_name: str | None = None
    created_at: datetime


class LeadOut(Timestamped):
    id: uuid.UUID
    reference_code: str
    name: str
    email: EmailStr
    phone: str | None = None
    preferred_contact: ContactMethod
    municipality: str | None = None
    province: str | None = None
    crop_type: str | None = None
    approx_hectares: float | None = None
    service_type: ServiceType | None = None
    desired_start: date | None = None
    desired_end: date | None = None
    message: str | None = None
    status: LeadStatus
    assigned_to_id: uuid.UUID | None = None
    assigned_to_name: str | None = None
    converted_customer_id: uuid.UUID | None = None
    lost_reason: str | None = None
    source: str
    consent_marketing: bool
    notes: list[LeadNoteOut] = Field(default_factory=list)


class LeadConvertRequest(BaseModel):
    customer_name: str | None = Field(default=None, max_length=200)
    create_user_account: bool = True
    user_email: EmailStr | None = None
    user_full_name: str | None = Field(default=None, max_length=200)


class LeadConvertResponse(BaseModel):
    customer_id: uuid.UUID
    user_id: uuid.UUID | None = None
    invitation_sent: bool
    message: str
