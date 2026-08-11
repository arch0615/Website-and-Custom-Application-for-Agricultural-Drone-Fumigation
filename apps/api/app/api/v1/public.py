"""Unauthenticated endpoints consumed by the marketing site, plus content CRUD."""

from __future__ import annotations

import uuid

import httpx
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, client_ip, scope_to_tenant
from app.core.config import settings
from app.core.database import utcnow
from app.core.errors import NotFoundError, ValidationError
from app.core.logging import get_logger
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.permissions import Permission
from app.models.content import GalleryItem, Service, Testimonial
from app.models.crm import Lead
from app.models.enums import AuditAction, MediaType, NotificationKind, ServiceType, UserRole
from app.models.identity import Organization, User
from app.schemas.common import MessageResponse
from app.schemas.content import (
    GalleryItemCreate,
    GalleryItemOut,
    GalleryItemUpdate,
    ServiceCreate,
    ServiceOut,
    ServiceUpdate,
    SiteInfoResponse,
    TestimonialOut,
)
from app.schemas.crm import PublicLeadCreate, PublicLeadResponse
from app.services import audit, compliance, email, ratelimit

logger = get_logger(__name__)

public_router = APIRouter(prefix="/public", tags=["public"])
content_router = APIRouter(prefix="/content", tags=["content"])


def _default_organization(db: DbSession) -> Organization:
    """The site is served by the first (and normally only) active organization."""
    organization = db.execute(
        select(Organization)
        .where(Organization.deleted_at.is_(None), Organization.is_active.is_(True))
        .order_by(Organization.created_at)
        .limit(1)
    ).scalar_one_or_none()
    if organization is None:
        raise NotFoundError("El sitio aún no está configurado.")
    return organization


def _verify_turnstile(token: str | None, ip: str) -> bool:
    if not settings.TURNSTILE_ENABLED or not settings.TURNSTILE_SECRET_KEY:
        return True
    if not token:
        return False
    try:
        with httpx.Client(timeout=6.0) as client:
            response = client.post(
                "https://challenges.cloudflare.com/turnstile/v0/siteverify",
                data={
                    "secret": settings.TURNSTILE_SECRET_KEY,
                    "response": token,
                    "remoteip": ip,
                },
            )
            return bool(response.json().get("success"))
    except Exception as exc:
        logger.warning("turnstile_check_failed", extra={"error": str(exc)})
        return True


# --------------------------------------------------------------- site content
@public_router.get("/site", response_model=SiteInfoResponse)
def site_info(db: DbSession) -> SiteInfoResponse:
    """Everything the marketing site needs, in one request."""
    organization = _default_organization(db)

    services = (
        db.execute(
            select(Service)
            .where(
                Service.organization_id == organization.id,
                Service.is_published.is_(True),
                Service.deleted_at.is_(None),
            )
            .order_by(Service.position, Service.title)
        )
        .scalars()
        .all()
    )
    gallery = (
        db.execute(
            select(GalleryItem)
            .where(
                GalleryItem.organization_id == organization.id,
                GalleryItem.is_published.is_(True),
                GalleryItem.deleted_at.is_(None),
            )
            .order_by(GalleryItem.position, GalleryItem.created_at.desc())
            .limit(60)
        )
        .scalars()
        .all()
    )
    testimonials = (
        db.execute(
            select(Testimonial)
            .where(
                Testimonial.organization_id == organization.id,
                Testimonial.is_published.is_(True),
                Testimonial.deleted_at.is_(None),
            )
            .order_by(Testimonial.position)
        )
        .scalars()
        .all()
    )

    from app.api.v1.metrics import public_stats

    return SiteInfoResponse(
        organization={
            "name": organization.name,
            "email": organization.email,
            "phone": organization.phone,
            "address": organization.address,
            "city": organization.city,
            "province": organization.province,
            "postal_code": organization.postal_code,
            "tax_id": organization.tax_id,
            "logo_key": organization.logo_key,
        },
        services=[ServiceOut.model_validate(s) for s in services],
        gallery=[GalleryItemOut.model_validate(g) for g in gallery],
        testimonials=[TestimonialOut.model_validate(t) for t in testimonials],
        stats=public_stats(db),
    )


@public_router.get("/services", response_model=list[ServiceOut])
def public_services(db: DbSession) -> list[ServiceOut]:
    organization = _default_organization(db)
    rows = (
        db.execute(
            select(Service)
            .where(
                Service.organization_id == organization.id,
                Service.is_published.is_(True),
                Service.deleted_at.is_(None),
            )
            .order_by(Service.position)
        )
        .scalars()
        .all()
    )
    return [ServiceOut.model_validate(s) for s in rows]


@public_router.get("/services/{slug}", response_model=ServiceOut)
def public_service(slug: str, db: DbSession) -> ServiceOut:
    organization = _default_organization(db)
    service = db.execute(
        select(Service).where(
            Service.organization_id == organization.id,
            Service.slug == slug,
            Service.is_published.is_(True),
            Service.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if service is None:
        raise NotFoundError("Servicio no encontrado.")
    return ServiceOut.model_validate(service)


@public_router.get("/gallery", response_model=list[GalleryItemOut])
def public_gallery(
    db: DbSession,
    service_type: ServiceType | None = Query(None),
    crop: str | None = Query(None),
    province: str | None = Query(None),
    media_type: MediaType | None = Query(None),
    limit: int = Query(60, ge=1, le=200),
) -> list[GalleryItemOut]:
    organization = _default_organization(db)

    stmt = select(GalleryItem).where(
        GalleryItem.organization_id == organization.id,
        GalleryItem.is_published.is_(True),
        GalleryItem.deleted_at.is_(None),
    )
    if service_type:
        stmt = stmt.where(GalleryItem.service_type == service_type)
    if crop:
        stmt = stmt.where(GalleryItem.crop.ilike(f"%{crop}%"))
    if province:
        stmt = stmt.where(GalleryItem.province.ilike(f"%{province}%"))
    if media_type:
        stmt = stmt.where(GalleryItem.media_type == media_type)

    rows = (
        db.execute(stmt.order_by(GalleryItem.position, GalleryItem.created_at.desc()).limit(limit))
        .scalars()
        .all()
    )
    return [GalleryItemOut.model_validate(g) for g in rows]


# ------------------------------------------------------------------ lead form
@public_router.post(
    "/leads", response_model=PublicLeadResponse, status_code=status.HTTP_201_CREATED
)
def submit_lead(payload: PublicLeadCreate, request: Request, db: DbSession) -> PublicLeadResponse:
    """The quote form. Rate-limited, honeypot-protected, GDPR-evidenced."""
    ip = client_ip(request)
    ratelimit.enforce_public_form(ip)

    # Honeypot: a real user never fills a field hidden from the layout.
    if payload.website:
        logger.info("lead_honeypot_triggered", extra={"ip": ip})
        return PublicLeadResponse(reference_code=compliance.new_lead_reference())

    if not _verify_turnstile(payload.turnstile_token, ip):
        raise ValidationError(
            "No se ha podido verificar que la solicitud sea legítima. Inténtelo de nuevo.",
            code="captcha_failed",
        )

    organization = _default_organization(db)
    reference = compliance.new_lead_reference()

    lead = Lead(
        organization_id=organization.id,
        reference_code=reference,
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        preferred_contact=payload.preferred_contact,
        municipality=payload.municipality,
        province=payload.province,
        crop_type=payload.crop_type,
        approx_hectares=payload.approx_hectares,
        service_type=payload.service_type,
        desired_start=payload.desired_start,
        desired_end=payload.desired_end,
        message=payload.message,
        attachment_key=payload.attachment_key,
        consent_privacy=payload.consent_privacy,
        consent_marketing=payload.consent_marketing,
        consent_at=utcnow(),
        consent_ip=ip,
        utm_source=payload.utm_source,
        utm_campaign=payload.utm_campaign,
        user_agent=(request.headers.get("User-Agent") or "")[:400] or None,
    )
    db.add(lead)
    db.flush()

    service_label = payload.service_type.value if payload.service_type else "Sin especificar"
    email.send(
        payload.email,
        "lead_confirmation",
        {
            "name": payload.name,
            "reference": reference,
            "service": service_label,
            "municipality": payload.municipality or "—",
            "hectares": payload.approx_hectares or "—",
        },
    )
    email.send(
        settings.TEAM_NOTIFICATION_EMAIL or (organization.email or settings.EMAIL_FROM),
        "lead_notification",
        {
            "reference": reference,
            "name": payload.name,
            "email": payload.email,
            "phone": payload.phone or "—",
            "municipality": payload.municipality or "—",
            "province": payload.province or "—",
            "crop": payload.crop_type or "—",
            "hectares": payload.approx_hectares or "—",
            "service": service_label,
            "message": payload.message or "—",
            "link": f"{settings.FRONTEND_URL}/app/solicitudes/{lead.id}",
        },
    )

    staff = (
        db.execute(
            select(User).where(
                User.organization_id == organization.id,
                User.role.in_([UserRole.ORG_ADMIN, UserRole.OPERATOR]),
                User.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    audit.notify_many(
        db,
        organization_id=organization.id,
        user_ids=[s.id for s in staff],
        kind=NotificationKind.LEAD_RECEIVED,
        title=f"Nueva solicitud: {payload.name}",
        body=f"{payload.municipality or ''} · {payload.approx_hectares or '?'} ha",
        link=f"/app/solicitudes/{lead.id}",
    )

    return PublicLeadResponse(reference_code=reference)


# -------------------------------------------------------------- content CRUD
@content_router.get("/services", response_model=Page[ServiceOut])
def list_services(
    principal: CurrentUser, db: DbSession, params: PageParams = Depends()
) -> Page[ServiceOut]:
    principal.require(Permission.CONTENT_READ)
    stmt = select(Service)
    stmt = scope_to_tenant(stmt, Service, principal)
    stmt = stmt.where(Service.deleted_at.is_(None))
    if params.q:
        stmt = stmt.where(Service.title.ilike(f"%{params.q}%"))
    stmt = apply_sort(stmt, Service, params.sort, "position")
    rows, total = paginate(db, stmt, params)
    return Page.build([ServiceOut.model_validate(s) for s in rows], total, params)


@content_router.post("/services", response_model=ServiceOut, status_code=status.HTTP_201_CREATED)
def create_service(payload: ServiceCreate, principal: CurrentUser, db: DbSession) -> ServiceOut:
    principal.require(Permission.CONTENT_WRITE)
    service = Service(**payload.model_dump(), organization_id=principal.organization_id)
    db.add(service)
    db.flush()
    audit.record(
        db,
        action=AuditAction.CREATE,
        user=principal.user,
        organization_id=principal.organization_id,
        entity_type="Service",
        entity_id=service.id,
        summary=f"Servicio creado: {service.title}",
    )
    return ServiceOut.model_validate(service)


@content_router.patch("/services/{service_id}", response_model=ServiceOut)
def update_service(
    service_id: uuid.UUID, payload: ServiceUpdate, principal: CurrentUser, db: DbSession
) -> ServiceOut:
    principal.require(Permission.CONTENT_WRITE)
    stmt = select(Service).where(Service.id == service_id)
    stmt = scope_to_tenant(stmt, Service, principal)
    service = db.execute(stmt).scalar_one_or_none()
    if service is None:
        raise NotFoundError("Servicio no encontrado.")

    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(service, key, value)
    return ServiceOut.model_validate(service)


@content_router.delete("/services/{service_id}", response_model=MessageResponse)
def delete_service(service_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> MessageResponse:
    principal.require(Permission.CONTENT_WRITE)
    stmt = select(Service).where(Service.id == service_id)
    stmt = scope_to_tenant(stmt, Service, principal)
    service = db.execute(stmt).scalar_one_or_none()
    if service is None:
        raise NotFoundError("Servicio no encontrado.")
    service.deleted_at = utcnow()
    return MessageResponse(message="Servicio eliminado.")


@content_router.get("/gallery", response_model=Page[GalleryItemOut])
def list_gallery(
    principal: CurrentUser, db: DbSession, params: PageParams = Depends()
) -> Page[GalleryItemOut]:
    principal.require(Permission.CONTENT_READ)
    stmt = select(GalleryItem)
    stmt = scope_to_tenant(stmt, GalleryItem, principal)
    stmt = stmt.where(GalleryItem.deleted_at.is_(None))
    if params.q:
        stmt = stmt.where(GalleryItem.title.ilike(f"%{params.q}%"))
    stmt = apply_sort(stmt, GalleryItem, params.sort, "position")
    rows, total = paginate(db, stmt, params)
    return Page.build([GalleryItemOut.model_validate(g) for g in rows], total, params)


@content_router.post("/gallery", response_model=GalleryItemOut, status_code=status.HTTP_201_CREATED)
def create_gallery_item(
    payload: GalleryItemCreate, principal: CurrentUser, db: DbSession
) -> GalleryItemOut:
    principal.require(Permission.CONTENT_WRITE)
    item = GalleryItem(**payload.model_dump(), organization_id=principal.organization_id)
    db.add(item)
    db.flush()
    return GalleryItemOut.model_validate(item)


@content_router.patch("/gallery/{item_id}", response_model=GalleryItemOut)
def update_gallery_item(
    item_id: uuid.UUID, payload: GalleryItemUpdate, principal: CurrentUser, db: DbSession
) -> GalleryItemOut:
    principal.require(Permission.CONTENT_WRITE)
    stmt = select(GalleryItem).where(GalleryItem.id == item_id)
    stmt = scope_to_tenant(stmt, GalleryItem, principal)
    item = db.execute(stmt).scalar_one_or_none()
    if item is None:
        raise NotFoundError("Elemento no encontrado.")

    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    return GalleryItemOut.model_validate(item)


@content_router.delete("/gallery/{item_id}", response_model=MessageResponse)
def delete_gallery_item(
    item_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> MessageResponse:
    principal.require(Permission.CONTENT_WRITE)
    stmt = select(GalleryItem).where(GalleryItem.id == item_id)
    stmt = scope_to_tenant(stmt, GalleryItem, principal)
    item = db.execute(stmt).scalar_one_or_none()
    if item is None:
        raise NotFoundError("Elemento no encontrado.")
    item.deleted_at = utcnow()
    return MessageResponse(message="Elemento eliminado.")
