"""Authentication: login, rotating refresh, reset, invitations, session info."""

from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession, client_ip
from app.core.config import settings
from app.core.database import utcnow
from app.core.errors import AuthenticationError, ConflictError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.core.permissions import permissions_for
from app.core.security import (
    create_access_token,
    generate_csrf_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)
from app.models.crm import Customer
from app.models.enums import AuditAction, UserRole, UserStatus
from app.models.identity import (
    Invitation,
    Notification,
    Organization,
    PasswordResetToken,
    RefreshToken,
    User,
)
from app.schemas.common import MessageResponse
from app.schemas.identity import (
    AcceptInvitationRequest,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    InvitationPreview,
    LoginRequest,
    RefreshResponse,
    ResetPasswordRequest,
    TokenResponse,
    UserMe,
)
from app.services import audit, email, ratelimit

logger = get_logger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


# --------------------------------------------------------------------- cookies
def _set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> str:
    """Access + refresh are httpOnly. The CSRF token is deliberately readable by
    JavaScript: the double-submit check compares it against a request header."""
    secure = settings.COOKIE_SECURE
    samesite = settings.COOKIE_SAMESITE
    domain = settings.COOKIE_DOMAIN or None

    response.set_cookie(
        settings.ACCESS_COOKIE_NAME,
        access_token,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        httponly=True,
        secure=secure,
        samesite=samesite,
        domain=domain,
        path="/",
    )
    response.set_cookie(
        settings.REFRESH_COOKIE_NAME,
        refresh_token,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        httponly=True,
        secure=secure,
        samesite=samesite,
        domain=domain,
        path="/",
    )
    csrf_token = generate_csrf_token()
    response.set_cookie(
        settings.CSRF_COOKIE_NAME,
        csrf_token,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        httponly=False,
        secure=secure,
        samesite=samesite,
        domain=domain,
        path="/",
    )
    return csrf_token


def _clear_auth_cookies(response: Response) -> None:
    for name in (
        settings.ACCESS_COOKIE_NAME,
        settings.REFRESH_COOKIE_NAME,
        settings.CSRF_COOKIE_NAME,
    ):
        response.delete_cookie(name, path="/", domain=settings.COOKIE_DOMAIN or None)


def _issue_refresh_token(
    db: DbSession, user: User, request: Request, family_id: uuid.UUID | None = None
) -> str:
    raw = generate_opaque_token(48)
    record = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw),
        family_id=family_id or uuid.uuid4(),
        expires_at=utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        user_agent=request.headers.get("User-Agent"),
        ip_address=client_ip(request),
        created_at=utcnow(),
    )
    db.add(record)
    db.flush()
    return raw


def _build_me(db: DbSession, user: User) -> UserMe:
    from app.schemas.identity import OrganizationOut

    organization = db.get(Organization, user.organization_id) if user.organization_id else None
    customer = db.get(Customer, user.customer_id) if user.customer_id else None
    unread = db.execute(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
    ).scalar_one()

    me = UserMe.model_validate(user)
    me.permissions = permissions_for(UserRole(user.role))
    me.organization = OrganizationOut.model_validate(organization) if organization else None
    me.customer_name = customer.name if customer else None
    me.unread_notifications = int(unread)
    return me


# ----------------------------------------------------------------------- login
@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest, request: Request, response: Response, db: DbSession
) -> TokenResponse:
    ip = client_ip(request)
    ratelimit.enforce_login(ip, payload.email)

    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()

    # Uniform failure message: never reveal whether the account exists.
    invalid = AuthenticationError("Correo electrónico o contraseña incorrectos.")

    if user is None or user.deleted_at is not None or not user.hashed_password:
        audit.record(
            db,
            action=AuditAction.LOGIN_FAILED,
            summary=f"Intento fallido para {payload.email}",
            ip_address=ip,
            user_agent=request.headers.get("User-Agent"),
        )
        raise invalid

    if user.is_locked:
        raise AuthenticationError(
            "La cuenta está bloqueada temporalmente por intentos fallidos. "
            f"Inténtelo de nuevo a partir de las {user.locked_until:%H:%M}.",
            code="account_locked",
        )

    if not verify_password(payload.password, user.hashed_password):
        user.failed_login_count += 1
        if user.failed_login_count >= settings.LOGIN_MAX_FAILED_ATTEMPTS:
            user.locked_until = utcnow() + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
            user.failed_login_count = 0
        audit.record(
            db,
            action=AuditAction.LOGIN_FAILED,
            user=user,
            summary="Contraseña incorrecta",
            ip_address=ip,
        )
        raise invalid

    if user.status == UserStatus.SUSPENDED:
        raise AuthenticationError("La cuenta está desactivada.", code="account_inactive")
    if user.status == UserStatus.INVITED:
        raise AuthenticationError(
            "La invitación aún no se ha aceptado. Revise su correo.", code="invitation_pending"
        )

    # Transparent upgrade if the hashing parameters have been strengthened.
    if password_needs_rehash(user.hashed_password):
        user.hashed_password = hash_password(payload.password)

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = utcnow()

    access_token = create_access_token(
        user.id, user.organization_id, str(user.role), user.customer_id
    )
    refresh_token = _issue_refresh_token(db, user, request)
    csrf_token = _set_auth_cookies(response, access_token, refresh_token)

    audit.record(db, action=AuditAction.LOGIN, user=user, summary="Inicio de sesión", ip_address=ip)
    ratelimit.reset(f"rl:login:email:{payload.email}")

    return TokenResponse(
        access_token=access_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        csrf_token=csrf_token,
        user=_build_me(db, user),
    )


@router.post("/refresh", response_model=RefreshResponse)
def refresh(request: Request, response: Response, db: DbSession) -> RefreshResponse:
    raw = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if not raw:
        raise AuthenticationError("No hay sesión activa.")

    record = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw))
    ).scalar_one_or_none()

    if record is None:
        _clear_auth_cookies(response)
        raise AuthenticationError("Sesión no válida.")

    # Reuse of an already-rotated token means the cookie was stolen: burn the family.
    if record.revoked_at is not None:
        db.query(RefreshToken).filter(RefreshToken.family_id == record.family_id).update(
            {"revoked_at": utcnow()}, synchronize_session=False
        )
        _clear_auth_cookies(response)
        logger.warning("refresh_token_reuse_detected", extra={"user_id": str(record.user_id)})
        raise AuthenticationError(
            "Se ha detectado un uso indebido de la sesión. Vuelva a iniciar sesión.",
            code="token_reuse",
        )

    if record.expires_at <= utcnow():
        _clear_auth_cookies(response)
        raise AuthenticationError("La sesión ha expirado.", code="token_expired")

    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        _clear_auth_cookies(response)
        raise AuthenticationError("La cuenta ya no está activa.")

    new_raw = _issue_refresh_token(db, user, request, family_id=record.family_id)
    record.revoked_at = utcnow()

    access_token = create_access_token(
        user.id, user.organization_id, str(user.role), user.customer_id
    )
    csrf_token = _set_auth_cookies(response, access_token, new_raw)

    return RefreshResponse(
        access_token=access_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        csrf_token=csrf_token,
    )


@router.post("/logout", response_model=MessageResponse)
def logout(request: Request, response: Response, db: DbSession) -> MessageResponse:
    raw = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if raw:
        record = db.execute(
            select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw))
        ).scalar_one_or_none()
        if record and record.revoked_at is None:
            record.revoked_at = utcnow()
            user = db.get(User, record.user_id)
            audit.record(db, action=AuditAction.LOGOUT, user=user, summary="Cierre de sesión")
    _clear_auth_cookies(response)
    return MessageResponse(message="Sesión cerrada.")


@router.get("/me", response_model=UserMe)
def me(principal: CurrentUser, db: DbSession) -> UserMe:
    return _build_me(db, principal.user)


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest, principal: CurrentUser, db: DbSession
) -> MessageResponse:
    user = principal.user
    if not user.hashed_password or not verify_password(
        payload.current_password, user.hashed_password
    ):
        raise ValidationError("La contraseña actual no es correcta.", code="wrong_password")
    if payload.current_password == payload.new_password:
        raise ValidationError("La nueva contraseña debe ser distinta de la actual.")

    user.hashed_password = hash_password(payload.new_password)
    # Changing the password invalidates every other session.
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)
    ).update({"revoked_at": utcnow()}, synchronize_session=False)

    audit.record(
        db,
        action=AuditAction.PASSWORD_RESET,
        user=user,
        summary="Contraseña cambiada por el usuario",
    )
    return MessageResponse(message="Contraseña actualizada. Vuelva a iniciar sesión.")


# -------------------------------------------------------------- password reset
@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(
    payload: ForgotPasswordRequest, request: Request, db: DbSession
) -> MessageResponse:
    ratelimit.enforce(f"rl:forgot:{client_ip(request)}", 5, 3600)

    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    # Always the same response, whether or not the account exists.
    generic = MessageResponse(
        message=(
            "Si existe una cuenta con ese correo, recibirá un enlace "
            "para restablecer la contraseña."
        )
    )
    if user is None or user.deleted_at is not None:
        return generic

    raw = generate_opaque_token(32)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=utcnow() + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
            created_at=utcnow(),
        )
    )
    email.send(
        user.email,
        "password_reset",
        {
            "name": user.full_name,
            "link": f"{settings.FRONTEND_URL}/restablecer-contrasena?token={raw}",
            "minutes": settings.PASSWORD_RESET_EXPIRE_MINUTES,
        },
    )
    return generic


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(payload: ResetPasswordRequest, db: DbSession) -> MessageResponse:
    record = db.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(payload.token))
    ).scalar_one_or_none()

    if record is None or record.used_at is not None or record.expires_at <= utcnow():
        raise ValidationError(
            "El enlace no es válido o ha caducado. Solicite uno nuevo.", code="invalid_token"
        )

    user = db.get(User, record.user_id)
    if user is None or user.deleted_at is not None:
        raise NotFoundError("La cuenta ya no existe.")

    user.hashed_password = hash_password(payload.password)
    user.failed_login_count = 0
    user.locked_until = None
    if user.status == UserStatus.INVITED:
        user.status = UserStatus.ACTIVE
    record.used_at = utcnow()

    db.query(RefreshToken).filter(
        RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)
    ).update({"revoked_at": utcnow()}, synchronize_session=False)

    audit.record(
        db, action=AuditAction.PASSWORD_RESET, user=user, summary="Contraseña restablecida"
    )
    return MessageResponse(message="Contraseña actualizada. Ya puede iniciar sesión.")


# ---------------------------------------------------------------- invitations
@router.get("/invitation/{token}", response_model=InvitationPreview)
def preview_invitation(token: str, db: DbSession) -> InvitationPreview:
    invitation = db.execute(
        select(Invitation).where(Invitation.token_hash == hash_token(token))
    ).scalar_one_or_none()
    if invitation is None or invitation.accepted_at is not None:
        raise NotFoundError("La invitación no existe o ya se ha utilizado.")
    if invitation.expires_at <= utcnow():
        raise ValidationError("La invitación ha caducado.", code="invitation_expired")

    organization = db.get(Organization, invitation.organization_id)
    return InvitationPreview(
        email=invitation.email,
        full_name=invitation.full_name,
        role=UserRole(invitation.role),
        organization_name=organization.name if organization else "",
        expires_at=invitation.expires_at,
    )


@router.post(
    "/accept-invitation", response_model=MessageResponse, status_code=status.HTTP_201_CREATED
)
def accept_invitation(payload: AcceptInvitationRequest, db: DbSession) -> MessageResponse:
    invitation = db.execute(
        select(Invitation).where(Invitation.token_hash == hash_token(payload.token))
    ).scalar_one_or_none()
    if invitation is None:
        raise NotFoundError("La invitación no existe.")
    if invitation.accepted_at is not None:
        raise ConflictError("Esta invitación ya se ha utilizado.")
    if invitation.expires_at <= utcnow():
        raise ValidationError("La invitación ha caducado.", code="invitation_expired")

    user = db.execute(select(User).where(User.email == invitation.email)).scalar_one_or_none()
    if user is None:
        user = User(
            organization_id=invitation.organization_id,
            customer_id=invitation.customer_id,
            email=invitation.email,
            full_name=payload.full_name or invitation.full_name,
            role=invitation.role,
        )
        db.add(user)

    user.hashed_password = hash_password(payload.password)
    user.status = UserStatus.ACTIVE
    user.is_email_verified = True
    if payload.full_name:
        user.full_name = payload.full_name

    invitation.accepted_at = utcnow()
    db.flush()

    audit.record(
        db,
        action=AuditAction.CREATE,
        user=user,
        organization_id=invitation.organization_id,
        entity_type="User",
        entity_id=user.id,
        summary="Invitación aceptada",
    )
    return MessageResponse(message="Cuenta activada. Ya puede iniciar sesión.")
