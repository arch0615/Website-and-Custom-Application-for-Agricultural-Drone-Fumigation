"""Request dependencies: authentication, tenant scoping and CSRF."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any

import jwt
from fastapi import Depends, Request
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import AuthenticationError, NotFoundError, PermissionDeniedError
from app.core.permissions import Permission, assert_permission
from app.core.security import decode_token
from app.models.enums import UserRole
from app.models.identity import Organization, User

DbSession = Annotated[Session, Depends(get_db)]

# Mutating verbs require the double-submit CSRF token when authenticated by cookie.
_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@dataclass(slots=True)
class Principal:
    """The authenticated caller plus everything needed to scope their queries."""

    user: User
    organization_id: uuid.UUID | None
    role: UserRole
    customer_id: uuid.UUID | None

    @property
    def id(self) -> uuid.UUID:
        return self.user.id

    @property
    def is_superadmin(self) -> bool:
        return self.role == UserRole.SUPERADMIN

    @property
    def is_client(self) -> bool:
        return self.role == UserRole.CLIENT

    def can(self, permission: Permission) -> bool:
        from app.core.permissions import has_permission

        return has_permission(self.role, permission)

    def require(self, permission: Permission) -> None:
        assert_permission(self.role, permission)


def _extract_token(request: Request) -> str | None:
    """Bearer header wins (API clients); cookie is the browser path."""
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return request.cookies.get(settings.ACCESS_COOKIE_NAME)


def _verify_csrf(request: Request, used_cookie_auth: bool) -> None:
    if request.method not in _UNSAFE_METHODS or not used_cookie_auth:
        return
    cookie_token = request.cookies.get(settings.CSRF_COOKIE_NAME)
    header_token = request.headers.get(settings.CSRF_HEADER_NAME)
    if not cookie_token or not header_token or cookie_token != header_token:
        raise PermissionDeniedError("Token CSRF ausente o no válido.", code="csrf_failed")


def get_current_principal(request: Request, db: DbSession) -> Principal:
    token = _extract_token(request)
    if not token:
        raise AuthenticationError("No se ha proporcionado autenticación.")

    used_cookie_auth = not request.headers.get("Authorization", "").lower().startswith("bearer ")
    _verify_csrf(request, used_cookie_auth)

    try:
        payload = decode_token(token, expected_type="access")
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("La sesión ha expirado.", code="token_expired") from exc
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Token no válido.") from exc

    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except (KeyError, ValueError) as exc:
        raise AuthenticationError("Token no válido.") from exc

    user = db.get(User, user_id)
    if user is None or user.deleted_at is not None:
        raise AuthenticationError("La cuenta ya no existe.")
    if not user.is_active:
        raise AuthenticationError("La cuenta está desactivada.", code="account_inactive")

    return Principal(
        user=user,
        organization_id=user.organization_id,
        role=UserRole(user.role),
        customer_id=user.customer_id,
    )


CurrentUser = Annotated[Principal, Depends(get_current_principal)]


def get_current_organization(principal: CurrentUser, db: DbSession) -> Organization:
    if principal.organization_id is None:
        raise PermissionDeniedError("El usuario no pertenece a ninguna organización.")
    org = db.get(Organization, principal.organization_id)
    if org is None or org.deleted_at is not None:
        raise NotFoundError("Organización no encontrada.")
    return org


CurrentOrg = Annotated[Organization, Depends(get_current_organization)]


def require_permission(permission: Permission) -> Callable[..., Principal]:
    """Route guard: ``dependencies=[Depends(require_permission(Permission.X))]``."""

    def _guard(principal: CurrentUser) -> Principal:
        principal.require(permission)
        return principal

    return _guard


def require_roles(*roles: UserRole) -> Callable[..., Principal]:
    def _guard(principal: CurrentUser) -> Principal:
        if principal.role not in roles:
            raise PermissionDeniedError(
                "Su rol no permite acceder a este recurso.",
                details={"allowed_roles": [r.value for r in roles]},
            )
        return principal

    return _guard


# ---------------------------------------------------------------- tenant scoping
def scope_to_tenant(stmt: Select[Any], model: Any, principal: Principal) -> Select[Any]:
    """Restrict a query to the caller's organization, and for CLIENT users to
    their own customer. Applied in the repository layer of every endpoint —
    this, not the UI, is what makes the app multi-tenant.
    """
    if not principal.is_superadmin:
        if principal.organization_id is None:
            raise PermissionDeniedError("El usuario no pertenece a ninguna organización.")
        stmt = stmt.where(model.organization_id == principal.organization_id)

    if principal.is_client and hasattr(model, "customer_id"):
        if principal.customer_id is None:
            # A client with no customer link must never see anything.
            raise PermissionDeniedError("La cuenta de cliente no está vinculada a un titular.")
        stmt = stmt.where(model.customer_id == principal.customer_id)

    return stmt


def active_only(stmt: Select[Any], model: Any, include_deleted: bool = False) -> Select[Any]:
    if not include_deleted and hasattr(model, "deleted_at"):
        stmt = stmt.where(model.deleted_at.is_(None))
    return stmt


def get_scoped_or_404(
    db: Session,
    model: Any,
    obj_id: uuid.UUID,
    principal: Principal,
    *,
    include_deleted: bool = False,
) -> Any:
    """Fetch one row, enforcing tenancy. Returns 404 (not 403) for foreign rows
    so the API never leaks the existence of another tenant's records.
    """
    stmt = select(model).where(model.id == obj_id)
    stmt = scope_to_tenant(stmt, model, principal)
    stmt = active_only(stmt, model, include_deleted)
    obj = db.execute(stmt).scalar_one_or_none()
    if obj is None:
        raise NotFoundError(f"{model.__name__} no encontrado.")
    return obj


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
