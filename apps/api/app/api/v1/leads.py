"""Lead inbox: the pipeline behind the public quote form, and conversion."""

from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core.config import settings
from app.core.database import utcnow
from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.permissions import Permission
from app.core.security import generate_opaque_token, hash_token
from app.models.crm import Customer, Lead, LeadNote
from app.models.enums import AuditAction, LeadStatus, UserRole, UserStatus
from app.models.identity import Invitation, Organization, User
from app.schemas.common import MessageResponse
from app.schemas.crm import (
    LeadConvertRequest,
    LeadConvertResponse,
    LeadNoteIn,
    LeadNoteOut,
    LeadOut,
    LeadUpdate,
)
from app.services import audit, email

router = APIRouter(prefix="/leads", tags=["leads"])


def _serialize(db: DbSession, lead: Lead) -> LeadOut:
    out = LeadOut.model_validate(lead)
    if lead.assigned_to_id:
        assignee = db.get(User, lead.assigned_to_id)
        out.assigned_to_name = assignee.full_name if assignee else None
    out.notes = [LeadNoteOut.model_validate(n) for n in lead.notes]
    return out


def _get_scoped(db: DbSession, principal: CurrentUser, lead_id: uuid.UUID) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None or lead.deleted_at is not None:
        raise NotFoundError("Solicitud no encontrada.")
    if not principal.is_superadmin and lead.organization_id != principal.organization_id:
        raise NotFoundError("Solicitud no encontrada.")
    return lead


@router.get("", response_model=Page[LeadOut])
def list_leads(
    principal: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(),
    lead_status: LeadStatus | None = Query(None, alias="status"),
    assigned_to_id: uuid.UUID | None = Query(None),
    unassigned: bool = Query(False),
) -> Page[LeadOut]:
    principal.require(Permission.LEAD_READ)

    stmt = select(Lead).where(Lead.deleted_at.is_(None))
    if not principal.is_superadmin:
        stmt = stmt.where(Lead.organization_id == principal.organization_id)
    if lead_status:
        stmt = stmt.where(Lead.status == lead_status)
    if assigned_to_id:
        stmt = stmt.where(Lead.assigned_to_id == assigned_to_id)
    if unassigned:
        stmt = stmt.where(Lead.assigned_to_id.is_(None))
    if params.q:
        like = f"%{params.q}%"
        stmt = stmt.where(
            Lead.name.ilike(like)
            | Lead.email.ilike(like)
            | Lead.reference_code.ilike(like)
            | Lead.municipality.ilike(like)
        )

    stmt = apply_sort(stmt, Lead, params.sort, "-created_at")
    rows, total = paginate(db, stmt, params)
    return Page.build([_serialize(db, lead) for lead in rows], total, params)


@router.get("/{lead_id}", response_model=LeadOut)
def get_lead(lead_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> LeadOut:
    principal.require(Permission.LEAD_READ)
    return _serialize(db, _get_scoped(db, principal, lead_id))


@router.patch("/{lead_id}", response_model=LeadOut)
def update_lead(
    lead_id: uuid.UUID, payload: LeadUpdate, principal: CurrentUser, db: DbSession
) -> LeadOut:
    principal.require(Permission.LEAD_WRITE)
    lead = _get_scoped(db, principal, lead_id)

    changes = payload.model_dump(exclude_unset=True)
    if changes.get("status") == LeadStatus.LOST and not (
        changes.get("lost_reason") or lead.lost_reason
    ):
        raise ValidationError("Indique el motivo de la pérdida.", code="lost_reason_required")

    before = {k: getattr(lead, k) for k in changes}
    for key, value in changes.items():
        setattr(lead, key, value)

    audit.record(
        db,
        action=AuditAction.UPDATE,
        user=principal.user,
        organization_id=lead.organization_id,
        entity_type="Lead",
        entity_id=lead.id,
        summary=f"Solicitud actualizada: {lead.reference_code}",
        data=audit.diff(before, changes),
    )
    return _serialize(db, lead)


@router.post("/{lead_id}/notes", response_model=LeadNoteOut, status_code=status.HTTP_201_CREATED)
def add_note(
    lead_id: uuid.UUID, payload: LeadNoteIn, principal: CurrentUser, db: DbSession
) -> LeadNoteOut:
    principal.require(Permission.LEAD_WRITE)
    lead = _get_scoped(db, principal, lead_id)

    note = LeadNote(
        lead_id=lead.id,
        author_id=principal.id,
        author_name=principal.user.full_name,
        body=payload.body,
        created_at=utcnow(),
    )
    db.add(note)
    db.flush()
    return LeadNoteOut.model_validate(note)


@router.post("/{lead_id}/convert", response_model=LeadConvertResponse)
def convert_lead(
    lead_id: uuid.UUID, payload: LeadConvertRequest, principal: CurrentUser, db: DbSession
) -> LeadConvertResponse:
    """Turn a won lead into a Customer, optionally inviting a client login."""
    principal.require(Permission.LEAD_CONVERT)
    lead = _get_scoped(db, principal, lead_id)

    if lead.converted_customer_id:
        raise ConflictError("Esta solicitud ya se ha convertido en cliente.")

    customer = Customer(
        organization_id=lead.organization_id,
        name=payload.customer_name or lead.name,
        contact_name=lead.name,
        email=lead.email,
        phone=lead.phone,
        municipality=lead.municipality,
        province=lead.province,
        notes=f"Creado desde la solicitud {lead.reference_code}.",
    )
    db.add(customer)
    db.flush()

    lead.converted_customer_id = customer.id
    lead.status = LeadStatus.WON

    user_id: uuid.UUID | None = None
    invitation_sent = False

    if payload.create_user_account:
        target_email = (payload.user_email or lead.email).lower()
        existing = db.execute(select(User).where(User.email == target_email)).scalar_one_or_none()
        if existing is not None and existing.deleted_at is None:
            raise ConflictError(
                f"Ya existe una cuenta con el correo {target_email}.", code="email_taken"
            )

        user = User(
            organization_id=lead.organization_id,
            customer_id=customer.id,
            email=target_email,
            full_name=payload.user_full_name or lead.name,
            phone=lead.phone,
            role=UserRole.CLIENT,
            status=UserStatus.INVITED,
        )
        db.add(user)
        db.flush()
        user_id = user.id

        raw = generate_opaque_token(32)
        db.add(
            Invitation(
                organization_id=lead.organization_id,
                customer_id=customer.id,
                email=target_email,
                full_name=user.full_name,
                role=UserRole.CLIENT,
                token_hash=hash_token(raw),
                expires_at=utcnow() + timedelta(days=settings.INVITATION_EXPIRE_DAYS),
                invited_by_id=principal.id,
            )
        )
        organization = db.get(Organization, lead.organization_id)
        invitation_sent = email.send(
            target_email,
            "invitation",
            {
                "name": user.full_name,
                "inviter": principal.user.full_name,
                "organization": organization.name if organization else "",
                "role": "Cliente",
                "link": f"{settings.FRONTEND_URL}/aceptar-invitacion?token={raw}",
                "days": settings.INVITATION_EXPIRE_DAYS,
            },
        )

    audit.record(
        db,
        action=AuditAction.UPDATE,
        user=principal.user,
        organization_id=lead.organization_id,
        entity_type="Lead",
        entity_id=lead.id,
        summary=f"Solicitud {lead.reference_code} convertida en cliente '{customer.name}'",
        data={"customer_id": str(customer.id), "user_id": str(user_id) if user_id else None},
    )

    return LeadConvertResponse(
        customer_id=customer.id,
        user_id=user_id,
        invitation_sent=invitation_sent,
        message=f"Cliente '{customer.name}' creado correctamente.",
    )


@router.delete("/{lead_id}", response_model=MessageResponse)
def delete_lead(lead_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> MessageResponse:
    principal.require(Permission.LEAD_DELETE)
    lead = _get_scoped(db, principal, lead_id)

    lead.deleted_at = utcnow()
    audit.record(
        db,
        action=AuditAction.DELETE,
        user=principal.user,
        organization_id=lead.organization_id,
        entity_type="Lead",
        entity_id=lead.id,
        summary=f"Solicitud eliminada: {lead.reference_code}",
    )
    return MessageResponse(message="Solicitud eliminada.")
