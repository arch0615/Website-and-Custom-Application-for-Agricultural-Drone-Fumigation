"""Notifications, saved views, incidents, uploads and the audit log."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request, Response, UploadFile, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession, active_only, scope_to_tenant
from app.core.config import settings
from app.core.database import utcnow
from app.core.errors import NotFoundError, ValidationError
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.permissions import Permission
from app.models.enums import AuditAction
from app.models.identity import AuditLog, Notification, SavedView
from app.models.job import Incident, Job
from app.schemas.common import (
    MessageResponse,
    PresignedUploadRequest,
    PresignedUploadResponse,
)
from app.schemas.identity import AuditLogOut, NotificationOut, SavedViewIn, SavedViewOut
from app.schemas.job import IncidentIn, IncidentOut, IncidentUpdate
from app.services import audit
from app.services.storage import build_key, get_storage, guess_content_type, validate_upload

router = APIRouter(tags=["misc"])


# ------------------------------------------------------------------- uploads
upload_router = APIRouter(prefix="/uploads", tags=["uploads"])


@upload_router.post("/presign", response_model=PresignedUploadResponse)
def presign_upload(
    payload: PresignedUploadRequest, principal: CurrentUser
) -> PresignedUploadResponse:
    """Hand the browser a short-lived URL so large files never cross the API."""
    validate_upload(payload.filename, payload.content_type, payload.size_bytes)

    organization_id = principal.organization_id or uuid.UUID(int=0)
    key = build_key(organization_id, payload.scope, payload.filename)
    presigned = get_storage().presign_upload(
        key, payload.content_type or guess_content_type(payload.filename)
    )
    return PresignedUploadResponse(
        upload_url=presigned.upload_url,
        file_key=presigned.file_key,
        method=presigned.method,
        fields=presigned.fields,
        expires_in=presigned.expires_in,
    )


@upload_router.put("/direct")
async def direct_upload(request: Request, key: str = Query(...)) -> dict:
    """Local-storage fallback target for the presigned URL in development."""
    body = await request.body()
    if len(body) > settings.max_upload_bytes:
        raise ValidationError(
            f"El archivo supera el tamaño máximo de {settings.MAX_UPLOAD_MB} MB.",
            code="file_too_large",
        )
    get_storage().put_object(key, body, request.headers.get("Content-Type"))
    return {"file_key": key, "size_bytes": len(body)}


@upload_router.post("/file", response_model=PresignedUploadResponse)
async def upload_file(
    principal: CurrentUser,
    file: UploadFile,
    scope: str = Query("misc", max_length=40),
) -> PresignedUploadResponse:
    """Single-request upload for small files (photos taken in the field)."""
    content = await file.read()
    validate_upload(file.filename or "archivo", file.content_type, len(content))

    organization_id = principal.organization_id or uuid.UUID(int=0)
    key = build_key(organization_id, scope, file.filename or "archivo")
    get_storage().put_object(key, content, file.content_type)

    return PresignedUploadResponse(
        upload_url="",
        file_key=key,
        method="POST",
        fields={},
        expires_in=0,
    )


@upload_router.get("/download")
def download(key: str = Query(...), filename: str | None = Query(None)) -> Response:
    """Local-storage fallback for presigned downloads."""
    data = get_storage().get_object(key)
    disposition = f'attachment; filename="{filename}"' if filename else "inline"
    return Response(
        data,
        media_type=guess_content_type(filename or key),
        headers={"Content-Disposition": disposition},
    )


# ------------------------------------------------------------- notifications
notification_router = APIRouter(prefix="/notifications", tags=["notifications"])


@notification_router.get("", response_model=Page[NotificationOut])
def list_notifications(
    principal: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(),
    unread_only: bool = Query(False),
) -> Page[NotificationOut]:
    stmt = select(Notification).where(Notification.user_id == principal.id)
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    stmt = stmt.order_by(Notification.created_at.desc())
    rows, total = paginate(db, stmt, params)
    return Page.build([NotificationOut.model_validate(n) for n in rows], total, params)


@notification_router.get("/unread-count")
def unread_count(principal: CurrentUser, db: DbSession) -> dict:
    count = db.execute(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == principal.id, Notification.read_at.is_(None))
    ).scalar_one()
    return {"unread": int(count)}


@notification_router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> NotificationOut:
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != principal.id:
        raise NotFoundError("Notificación no encontrada.")
    notification.read_at = notification.read_at or utcnow()
    return NotificationOut.model_validate(notification)


@notification_router.post("/read-all", response_model=MessageResponse)
def mark_all_read(principal: CurrentUser, db: DbSession) -> MessageResponse:
    db.query(Notification).filter(
        Notification.user_id == principal.id, Notification.read_at.is_(None)
    ).update({"read_at": utcnow()}, synchronize_session=False)
    return MessageResponse(message="Notificaciones marcadas como leídas.")


@notification_router.delete("/{notification_id}", response_model=MessageResponse)
def delete_notification(
    notification_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> MessageResponse:
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != principal.id:
        raise NotFoundError("Notificación no encontrada.")
    db.delete(notification)
    return MessageResponse(message="Notificación eliminada.")


# -------------------------------------------------------------- saved views
view_router = APIRouter(prefix="/saved-views", tags=["saved-views"])


@view_router.get("", response_model=list[SavedViewOut])
def list_views(
    principal: CurrentUser, db: DbSession, entity: str | None = Query(None)
) -> list[SavedViewOut]:
    stmt = select(SavedView).where(SavedView.user_id == principal.id)
    if entity:
        stmt = stmt.where(SavedView.entity == entity)
    rows = db.execute(stmt.order_by(SavedView.name)).scalars().all()
    return [SavedViewOut.model_validate(v) for v in rows]


@view_router.post("", response_model=SavedViewOut, status_code=status.HTTP_201_CREATED)
def create_view(payload: SavedViewIn, principal: CurrentUser, db: DbSession) -> SavedViewOut:
    existing = db.execute(
        select(SavedView).where(
            SavedView.user_id == principal.id,
            SavedView.entity == payload.entity,
            SavedView.name == payload.name,
        )
    ).scalar_one_or_none()

    if existing:
        existing.params = payload.params
        existing.is_default = payload.is_default
        db.flush()
        return SavedViewOut.model_validate(existing)

    view = SavedView(user_id=principal.id, **payload.model_dump())
    db.add(view)
    db.flush()
    return SavedViewOut.model_validate(view)


@view_router.delete("/{view_id}", response_model=MessageResponse)
def delete_view(view_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> MessageResponse:
    view = db.get(SavedView, view_id)
    if view is None or view.user_id != principal.id:
        raise NotFoundError("Vista no encontrada.")
    db.delete(view)
    return MessageResponse(message="Vista eliminada.")


# ---------------------------------------------------------------- incidents
incident_router = APIRouter(prefix="/incidents", tags=["incidents"])


def _incident_out(db: DbSession, incident: Incident) -> IncidentOut:
    out = IncidentOut.model_validate(incident)
    if incident.job_id:
        job = db.get(Job, incident.job_id)
        out.job_code = job.code if job else None
    return out


@incident_router.get("", response_model=Page[IncidentOut])
def list_incidents(
    principal: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(),
    job_id: uuid.UUID | None = Query(None),
    unresolved_only: bool = Query(False),
) -> Page[IncidentOut]:
    principal.require(Permission.INCIDENT_READ)

    stmt = select(Incident)
    stmt = scope_to_tenant(stmt, Incident, principal)
    stmt = active_only(stmt, Incident)
    if job_id:
        stmt = stmt.where(Incident.job_id == job_id)
    if unresolved_only:
        stmt = stmt.where(Incident.resolved_at.is_(None))
    if params.q:
        like = f"%{params.q}%"
        stmt = stmt.where(Incident.title.ilike(like) | Incident.description.ilike(like))

    stmt = apply_sort(stmt, Incident, params.sort, "-occurred_at")
    rows, total = paginate(db, stmt, params)
    return Page.build([_incident_out(db, i) for i in rows], total, params)


@incident_router.post("", response_model=IncidentOut, status_code=status.HTTP_201_CREATED)
def create_incident(payload: IncidentIn, principal: CurrentUser, db: DbSession) -> IncidentOut:
    principal.require(Permission.INCIDENT_WRITE)

    incident = Incident(
        organization_id=principal.organization_id,
        **payload.model_dump(exclude={"occurred_at"}),
        occurred_at=payload.occurred_at or utcnow(),
        reported_by_id=principal.id,
    )
    db.add(incident)
    db.flush()

    audit.record(
        db,
        action=AuditAction.CREATE,
        user=principal.user,
        organization_id=principal.organization_id,
        entity_type="Incident",
        entity_id=incident.id,
        summary=f"Incidencia registrada: {incident.title} ({incident.severity})",
    )
    return _incident_out(db, incident)


@incident_router.patch("/{incident_id}", response_model=IncidentOut)
def update_incident(
    incident_id: uuid.UUID, payload: IncidentUpdate, principal: CurrentUser, db: DbSession
) -> IncidentOut:
    principal.require(Permission.INCIDENT_WRITE)

    stmt = select(Incident).where(Incident.id == incident_id)
    stmt = scope_to_tenant(stmt, Incident, principal)
    incident = db.execute(stmt).scalar_one_or_none()
    if incident is None:
        raise NotFoundError("Incidencia no encontrada.")

    changes = payload.model_dump(exclude_unset=True, exclude={"resolved"})
    for key, value in changes.items():
        setattr(incident, key, value)
    if payload.resolved is True and incident.resolved_at is None:
        incident.resolved_at = utcnow()
    if payload.resolved is False:
        incident.resolved_at = None

    return _incident_out(db, incident)


@incident_router.delete("/{incident_id}", response_model=MessageResponse)
def delete_incident(
    incident_id: uuid.UUID, principal: CurrentUser, db: DbSession
) -> MessageResponse:
    principal.require(Permission.INCIDENT_WRITE)
    stmt = select(Incident).where(Incident.id == incident_id)
    stmt = scope_to_tenant(stmt, Incident, principal)
    incident = db.execute(stmt).scalar_one_or_none()
    if incident is None:
        raise NotFoundError("Incidencia no encontrada.")
    incident.deleted_at = utcnow()
    return MessageResponse(message="Incidencia eliminada.")


# ---------------------------------------------------------------- audit log
audit_router = APIRouter(prefix="/audit", tags=["audit"])


@audit_router.get("", response_model=Page[AuditLogOut])
def list_audit(
    principal: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(),
    entity_type: str | None = Query(None),
    entity_id: uuid.UUID | None = Query(None),
    action: AuditAction | None = Query(None),
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
) -> Page[AuditLogOut]:
    principal.require(Permission.AUDIT_READ)

    stmt = select(AuditLog)
    if not principal.is_superadmin:
        stmt = stmt.where(AuditLog.organization_id == principal.organization_id)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if date_from:
        stmt = stmt.where(AuditLog.created_at >= date_from)
    if date_to:
        stmt = stmt.where(AuditLog.created_at <= date_to)
    if params.q:
        stmt = stmt.where(AuditLog.summary.ilike(f"%{params.q}%"))

    stmt = stmt.order_by(AuditLog.created_at.desc())
    rows, total = paginate(db, stmt, params)
    return Page.build([AuditLogOut.model_validate(a) for a in rows], total, params)
