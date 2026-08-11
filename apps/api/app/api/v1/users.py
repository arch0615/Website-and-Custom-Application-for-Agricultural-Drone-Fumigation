"""User and membership CRUD, plus operator certification profiles."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession
from app.core.config import settings
from app.core.database import utcnow
from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError, ValidationError
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.permissions import Permission
from app.core.security import generate_opaque_token, hash_token
from app.models.enums import AuditAction, UserRole, UserStatus
from app.models.identity import Invitation, OperatorProfile, Organization, RefreshToken, User
from app.schemas.common import MessageResponse
from app.schemas.identity import (
    OperatorProfileOut,
    UserInvite,
    UserOut,
    UserUpdate,
)
from app.services import audit, email

router = APIRouter(prefix="/users", tags=["users"])

ROLE_LABELS = {
    UserRole.SUPERADMIN: "Superadministrador",
    UserRole.ORG_ADMIN: "Administrador",
    UserRole.OPERATOR: "Operador",
    UserRole.CLIENT: "Cliente",
    UserRole.VIEWER: "Consulta",
}


def _serialize(user: User) -> UserOut:
    out = UserOut.model_validate(user)
    if user.operator_profile:
        profile = OperatorProfileOut.model_validate(user.operator_profile)
        expiry = user.operator_profile.licence_expiry
        profile.is_licence_valid = expiry is not None and expiry >= date.today()
        profile.days_to_expiry = (expiry - date.today()).days if expiry else None
        out.operator_profile = profile
    return out


def _assert_can_manage(principal: CurrentUser, target: User) -> None:
    if principal.is_superadmin:
        return
    if target.organization_id != principal.organization_id:
        raise NotFoundError("Usuario no encontrado.")
    if target.role == UserRole.SUPERADMIN:
        raise PermissionDeniedError("No puede gestionar cuentas de plataforma.")


def _count_active_admins(db: DbSession, organization_id: uuid.UUID) -> int:
    return int(
        db.execute(
            select(func.count())
            .select_from(User)
            .where(
                User.organization_id == organization_id,
                User.role == UserRole.ORG_ADMIN,
                User.status == UserStatus.ACTIVE,
                User.deleted_at.is_(None),
            )
        ).scalar_one()
    )


@router.get("", response_model=Page[UserOut])
def list_users(
    principal: CurrentUser,
    db: DbSession,
    params: PageParams = Depends(),
    role: UserRole | None = Query(None),
    user_status: UserStatus | None = Query(None, alias="status"),
    customer_id: uuid.UUID | None = Query(None),
    include_deleted: bool = Query(False),
) -> Page[UserOut]:
    principal.require(Permission.USER_READ)

    stmt = select(User)
    if not principal.is_superadmin:
        stmt = stmt.where(User.organization_id == principal.organization_id)
    if not include_deleted:
        stmt = stmt.where(User.deleted_at.is_(None))
    if role:
        stmt = stmt.where(User.role == role)
    if user_status:
        stmt = stmt.where(User.status == user_status)
    if customer_id:
        stmt = stmt.where(User.customer_id == customer_id)
    if params.q:
        like = f"%{params.q}%"
        stmt = stmt.where(User.full_name.ilike(like) | User.email.ilike(like))

    stmt = apply_sort(stmt, User, params.sort, "full_name")
    rows, total = paginate(db, stmt, params)
    return Page.build([_serialize(u) for u in rows], total, params)


@router.get("/operators", response_model=list[UserOut])
def list_operators(principal: CurrentUser, db: DbSession) -> list[UserOut]:
    """Assignable pilots — used by the job scheduling screens."""
    principal.require(Permission.USER_READ)
    stmt = select(User).where(
        User.organization_id == principal.organization_id,
        User.role == UserRole.OPERATOR,
        User.status == UserStatus.ACTIVE,
        User.deleted_at.is_(None),
    )
    return [_serialize(u) for u in db.execute(stmt).scalars().all()]


@router.post("/invite", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def invite_user(payload: UserInvite, principal: CurrentUser, db: DbSession) -> UserOut:
    principal.require(Permission.USER_INVITE)

    if payload.role == UserRole.SUPERADMIN and not principal.is_superadmin:
        raise PermissionDeniedError("No puede crear cuentas de plataforma.")
    if payload.role == UserRole.CLIENT and payload.customer_id is None:
        raise ValidationError(
            "Una cuenta de cliente debe estar vinculada a un titular.", code="customer_required"
        )
    if principal.organization_id is None:
        raise PermissionDeniedError("El usuario no pertenece a ninguna organización.")

    existing = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if existing is not None and existing.deleted_at is None:
        raise ConflictError("Ya existe una cuenta con ese correo electrónico.")

    user = User(
        organization_id=principal.organization_id,
        customer_id=payload.customer_id,
        email=payload.email,
        full_name=payload.full_name,
        phone=payload.phone,
        locale=payload.locale,
        role=payload.role,
        status=UserStatus.INVITED,
    )
    db.add(user)
    db.flush()

    if payload.operator_profile or payload.role == UserRole.OPERATOR:
        data = payload.operator_profile.model_dump() if payload.operator_profile else {}
        db.add(OperatorProfile(user_id=user.id, **data))

    raw = generate_opaque_token(32)
    db.add(
        Invitation(
            organization_id=principal.organization_id,
            customer_id=payload.customer_id,
            email=payload.email,
            full_name=payload.full_name,
            role=payload.role,
            token_hash=hash_token(raw),
            expires_at=utcnow() + timedelta(days=settings.INVITATION_EXPIRE_DAYS),
            invited_by_id=principal.id,
        )
    )

    organization = db.get(Organization, principal.organization_id)
    email.send(
        payload.email,
        "invitation",
        {
            "name": payload.full_name,
            "inviter": principal.user.full_name,
            "organization": organization.name if organization else "",
            "role": ROLE_LABELS.get(payload.role, payload.role.value),
            "link": f"{settings.FRONTEND_URL}/aceptar-invitacion?token={raw}",
            "days": settings.INVITATION_EXPIRE_DAYS,
        },
    )

    audit.record(
        db,
        action=AuditAction.CREATE,
        user=principal.user,
        organization_id=principal.organization_id,
        entity_type="User",
        entity_id=user.id,
        summary=f"Invitación enviada a {payload.email} ({payload.role.value})",
    )
    db.refresh(user)
    return _serialize(user)


@router.post("/{user_id}/resend-invite", response_model=MessageResponse)
def resend_invitation(user_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> MessageResponse:
    principal.require(Permission.USER_INVITE)
    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise NotFoundError("Usuario no encontrado.")
    _assert_can_manage(principal, user)
    if user.status != UserStatus.INVITED:
        raise ConflictError("Esta cuenta ya está activa.")

    db.query(Invitation).filter(
        Invitation.email == user.email, Invitation.accepted_at.is_(None)
    ).delete(synchronize_session=False)

    raw = generate_opaque_token(32)
    db.add(
        Invitation(
            organization_id=user.organization_id,
            customer_id=user.customer_id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            token_hash=hash_token(raw),
            expires_at=utcnow() + timedelta(days=settings.INVITATION_EXPIRE_DAYS),
            invited_by_id=principal.id,
        )
    )
    organization = db.get(Organization, user.organization_id) if user.organization_id else None
    email.send(
        user.email,
        "invitation",
        {
            "name": user.full_name,
            "inviter": principal.user.full_name,
            "organization": organization.name if organization else "",
            "role": ROLE_LABELS.get(UserRole(user.role), str(user.role)),
            "link": f"{settings.FRONTEND_URL}/aceptar-invitacion?token={raw}",
            "days": settings.INVITATION_EXPIRE_DAYS,
        },
    )
    return MessageResponse(message="Invitación reenviada.")


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> UserOut:
    if user_id != principal.id:
        principal.require(Permission.USER_READ)
    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise NotFoundError("Usuario no encontrado.")
    if user_id != principal.id:
        _assert_can_manage(principal, user)
    return _serialize(user)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID, payload: UserUpdate, principal: CurrentUser, db: DbSession
) -> UserOut:
    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise NotFoundError("Usuario no encontrado.")

    is_self = user_id == principal.id
    changes = payload.model_dump(exclude_unset=True, exclude={"operator_profile"})

    # Users may edit their own profile; only admins may change role or status.
    privileged = {"role", "status", "customer_id"}
    if is_self and (privileged & changes.keys()):
        raise PermissionDeniedError("No puede modificar su propio rol o estado.")
    if not is_self:
        principal.require(Permission.USER_UPDATE)
        _assert_can_manage(principal, user)

    if changes.get("role") == UserRole.SUPERADMIN and not principal.is_superadmin:
        raise PermissionDeniedError("No puede asignar el rol de plataforma.")

    # Never let an organization lose its last administrator.
    losing_admin = (
        user.role == UserRole.ORG_ADMIN
        and user.status == UserStatus.ACTIVE
        and (
            changes.get("role", user.role) != UserRole.ORG_ADMIN
            or changes.get("status", user.status) != UserStatus.ACTIVE
        )
    )
    if (
        losing_admin
        and user.organization_id
        and _count_active_admins(db, user.organization_id) <= 1
    ):
        raise ConflictError(
            "La organización debe conservar al menos un administrador activo.",
            code="last_admin",
        )

    before = {k: getattr(user, k) for k in changes}
    for key, value in changes.items():
        setattr(user, key, value)

    if payload.operator_profile is not None:
        profile = user.operator_profile
        if profile is None:
            profile = OperatorProfile(user_id=user.id)
            db.add(profile)
        for key, value in payload.operator_profile.model_dump(exclude_unset=True).items():
            setattr(profile, key, value)

    if "status" in changes and changes["status"] != UserStatus.ACTIVE:
        db.query(RefreshToken).filter(
            RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)
        ).update({"revoked_at": utcnow()}, synchronize_session=False)

    action = AuditAction.ROLE_CHANGE if "role" in changes else AuditAction.UPDATE
    audit.record(
        db,
        action=action,
        user=principal.user,
        organization_id=user.organization_id,
        entity_type="User",
        entity_id=user.id,
        summary=f"Usuario actualizado: {user.email}",
        data=audit.diff(before, changes),
    )
    db.flush()
    db.refresh(user)
    return _serialize(user)


@router.delete("/{user_id}", response_model=MessageResponse)
def deactivate_user(user_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> MessageResponse:
    principal.require(Permission.USER_DELETE)

    if user_id == principal.id:
        raise ConflictError("No puede desactivar su propia cuenta.")

    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise NotFoundError("Usuario no encontrado.")
    _assert_can_manage(principal, user)

    if (
        user.role == UserRole.ORG_ADMIN
        and user.organization_id
        and _count_active_admins(db, user.organization_id) <= 1
    ):
        raise ConflictError(
            "La organización debe conservar al menos un administrador activo.", code="last_admin"
        )

    user.status = UserStatus.SUSPENDED
    user.deleted_at = utcnow()
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)
    ).update({"revoked_at": utcnow()}, synchronize_session=False)

    audit.record(
        db,
        action=AuditAction.DELETE,
        user=principal.user,
        organization_id=user.organization_id,
        entity_type="User",
        entity_id=user.id,
        summary=f"Usuario desactivado: {user.email}",
    )
    return MessageResponse(message="Usuario desactivado.")


@router.post("/{user_id}/restore", response_model=UserOut)
def restore_user(user_id: uuid.UUID, principal: CurrentUser, db: DbSession) -> UserOut:
    principal.require(Permission.USER_UPDATE)
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("Usuario no encontrado.")
    _assert_can_manage(principal, user)

    user.deleted_at = None
    user.status = UserStatus.ACTIVE if user.hashed_password else UserStatus.INVITED

    audit.record(
        db,
        action=AuditAction.RESTORE,
        user=principal.user,
        organization_id=user.organization_id,
        entity_type="User",
        entity_id=user.id,
        summary=f"Usuario restaurado: {user.email}",
    )
    return _serialize(user)
