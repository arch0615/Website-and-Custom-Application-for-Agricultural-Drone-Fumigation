"""Organization CRUD. Creation and deletion are platform-level operations."""

from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, status
from slugify import slugify
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core.config import settings
from app.core.database import utcnow
from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.permissions import Permission
from app.core.security import generate_opaque_token, hash_token
from app.models.enums import AuditAction, UserRole, UserStatus
from app.models.identity import Invitation, Organization, User
from app.schemas.common import MessageResponse
from app.schemas.identity import OrganizationCreate, OrganizationOut, OrganizationUpdate
from app.services import audit, email

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.get("", response_model=Page[OrganizationOut])
def list_organizations(
    principal: CurrentUser, db: DbSession, params: PageParams = Depends()
) -> Page[OrganizationOut]:
    principal.require(Permission.ORG_READ)

    stmt = select(Organization).where(Organization.deleted_at.is_(None))
    if not principal.is_superadmin:
        stmt = stmt.where(Organization.id == principal.organization_id)
    if params.q:
        like = f"%{params.q}%"
        stmt = stmt.where(Organization.name.ilike(like) | Organization.slug.ilike(like))

    stmt = apply_sort(stmt, Organization, params.sort, "name")
    rows, total = paginate(db, stmt, params)
    return Page.build([OrganizationOut.model_validate(r) for r in rows], total, params)


@router.post("", response_model=OrganizationOut, status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: OrganizationCreate, principal: CurrentUser, db: DbSession
) -> OrganizationOut:
    principal.require(Permission.ORG_CREATE)

    slug = payload.slug or slugify(payload.name)
    if db.execute(select(Organization).where(Organization.slug == slug)).scalar_one_or_none():
        raise ConflictError(f"Ya existe una organización con el identificador '{slug}'.")

    organization = Organization(
        **payload.model_dump(exclude={"slug", "admin_email", "admin_name"}),
        slug=slug,
        timezone=settings.DEFAULT_TIMEZONE,
        wind_speed_limit_ms=settings.DEFAULT_WIND_SPEED_LIMIT_MS,
    )
    db.add(organization)
    db.flush()

    if payload.admin_email:
        raw = generate_opaque_token(32)
        db.add(
            Invitation(
                organization_id=organization.id,
                email=payload.admin_email.lower(),
                full_name=payload.admin_name or payload.admin_email,
                role=UserRole.ORG_ADMIN,
                token_hash=hash_token(raw),
                expires_at=utcnow() + timedelta(days=settings.INVITATION_EXPIRE_DAYS),
                invited_by_id=principal.id,
            )
        )
        email.send(
            payload.admin_email,
            "invitation",
            {
                "name": payload.admin_name or payload.admin_email,
                "inviter": principal.user.full_name,
                "organization": organization.name,
                "role": "Administrador",
                "link": f"{settings.FRONTEND_URL}/aceptar-invitacion?token={raw}",
                "days": settings.INVITATION_EXPIRE_DAYS,
            },
        )

    audit.record(
        db,
        action=AuditAction.CREATE,
        user=principal.user,
        organization_id=organization.id,
        entity_type="Organization",
        entity_id=organization.id,
        summary=f"Organización creada: {organization.name}",
    )
    return OrganizationOut.model_validate(organization)


@router.get("/current", response_model=OrganizationOut)
def get_current(principal: CurrentUser, db: DbSession) -> OrganizationOut:
    principal.require(Permission.ORG_READ)
    if principal.organization_id is None:
        raise NotFoundError("El usuario no pertenece a ninguna organización.")
    organization = db.get(Organization, principal.organization_id)
    if organization is None or organization.deleted_at is not None:
        raise NotFoundError("Organización no encontrada.")
    return OrganizationOut.model_validate(organization)


@router.get("/{org_id}", response_model=OrganizationOut)
def get_organization(org_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> OrganizationOut:
    principal.require(Permission.ORG_READ)
    if not principal.is_superadmin and org_id != principal.organization_id:
        raise NotFoundError("Organización no encontrada.")
    organization = db.get(Organization, org_id)
    if organization is None or organization.deleted_at is not None:
        raise NotFoundError("Organización no encontrada.")
    return OrganizationOut.model_validate(organization)


@router.patch("/{org_id}", response_model=OrganizationOut)
def update_organization(
    org_id: uuid.UUID, payload: OrganizationUpdate, principal: CurrentUser, db: DbSession
) -> OrganizationOut:
    principal.require(Permission.ORG_UPDATE)
    if not principal.is_superadmin and org_id != principal.organization_id:
        raise NotFoundError("Organización no encontrada.")

    organization = db.get(Organization, org_id)
    if organization is None or organization.deleted_at is not None:
        raise NotFoundError("Organización no encontrada.")

    changes = payload.model_dump(exclude_unset=True)
    before = {k: getattr(organization, k) for k in changes}
    for key, value in changes.items():
        setattr(organization, key, value)

    audit.record(
        db,
        action=AuditAction.UPDATE,
        user=principal.user,
        organization_id=organization.id,
        entity_type="Organization",
        entity_id=organization.id,
        summary="Datos de la organización actualizados",
        data=audit.diff(before, changes),
    )
    return OrganizationOut.model_validate(organization)


@router.delete("/{org_id}", response_model=MessageResponse)
def delete_organization(
    org_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> MessageResponse:
    principal.require(Permission.ORG_DELETE)

    organization = db.get(Organization, org_id)
    if organization is None or organization.deleted_at is not None:
        raise NotFoundError("Organización no encontrada.")
    if organization.id == principal.organization_id:
        raise PermissionDeniedError("No puede eliminar su propia organización.")

    organization.deleted_at = utcnow()
    organization.is_active = False
    # Deactivating the org deactivates its members.
    db.query(User).filter(User.organization_id == organization.id).update(
        {"status": UserStatus.SUSPENDED}, synchronize_session=False
    )

    audit.record(
        db,
        action=AuditAction.DELETE,
        user=principal.user,
        organization_id=organization.id,
        entity_type="Organization",
        entity_id=organization.id,
        summary=f"Organización eliminada: {organization.name}",
    )
    return MessageResponse(message="Organización eliminada.")
