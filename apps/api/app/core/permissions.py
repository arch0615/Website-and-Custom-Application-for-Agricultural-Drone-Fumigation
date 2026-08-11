"""The permission matrix, declared once and enforced in the service layer.

Two independent controls are applied to every request:
  1. ``require`` — does this role hold this permission at all?
  2. tenant scoping — is the row inside the caller's organization, and for
     CLIENT users, inside their own customer record?

The UI never decides visibility. It only mirrors what these rules already say.
"""

from __future__ import annotations

from enum import StrEnum

from app.core.errors import PermissionDeniedError
from app.models.enums import UserRole


class Permission(StrEnum):
    # Organization
    ORG_READ = "org:read"
    ORG_UPDATE = "org:update"
    ORG_CREATE = "org:create"
    ORG_DELETE = "org:delete"

    # Users
    USER_READ = "user:read"
    USER_INVITE = "user:invite"
    USER_UPDATE = "user:update"
    USER_DELETE = "user:delete"

    # Customers
    CUSTOMER_READ = "customer:read"
    CUSTOMER_WRITE = "customer:write"
    CUSTOMER_DELETE = "customer:delete"

    # Leads
    LEAD_READ = "lead:read"
    LEAD_WRITE = "lead:write"
    LEAD_DELETE = "lead:delete"
    LEAD_CONVERT = "lead:convert"

    # Parcels
    PARCEL_READ = "parcel:read"
    PARCEL_WRITE = "parcel:write"
    PARCEL_DELETE = "parcel:delete"
    PARCEL_IMPORT = "parcel:import"

    # Prescriptions
    PRESCRIPTION_READ = "prescription:read"
    PRESCRIPTION_WRITE = "prescription:write"
    PRESCRIPTION_DELETE = "prescription:delete"

    # Catalogs
    CATALOG_READ = "catalog:read"
    CATALOG_WRITE = "catalog:write"
    CATALOG_DELETE = "catalog:delete"

    # Jobs
    JOB_READ = "job:read"
    JOB_WRITE = "job:write"
    JOB_DELETE = "job:delete"
    JOB_EXECUTE = "job:execute"  # start / pause / complete in the field
    JOB_VERIFY = "job:verify"  # supervisor sign-off
    JOB_REQUEST = "job:request"  # a client asking for work

    # Compliance
    RECORD_READ = "record:read"
    RECORD_SIGN = "record:sign"
    RECORD_AMEND = "record:amend"
    RECORD_EXPORT = "record:export"

    # Incidents
    INCIDENT_READ = "incident:read"
    INCIDENT_WRITE = "incident:write"

    # Metrics and content
    METRICS_READ = "metrics:read"
    CONTENT_READ = "content:read"
    CONTENT_WRITE = "content:write"

    # Audit
    AUDIT_READ = "audit:read"


_ALL = set(Permission)

_ORG_ADMIN: set[Permission] = _ALL - {Permission.ORG_CREATE, Permission.ORG_DELETE}

_OPERATOR: set[Permission] = {
    Permission.ORG_READ,
    Permission.USER_READ,
    Permission.CUSTOMER_READ,
    Permission.PARCEL_READ,
    Permission.PARCEL_WRITE,
    Permission.PRESCRIPTION_READ,
    Permission.CATALOG_READ,
    Permission.JOB_READ,
    Permission.JOB_WRITE,
    Permission.JOB_EXECUTE,
    Permission.RECORD_READ,
    Permission.RECORD_EXPORT,
    Permission.INCIDENT_READ,
    Permission.INCIDENT_WRITE,
    Permission.METRICS_READ,
    Permission.CONTENT_READ,
}

_CLIENT: set[Permission] = {
    Permission.PARCEL_READ,
    Permission.PRESCRIPTION_READ,
    Permission.JOB_READ,
    Permission.JOB_REQUEST,
    Permission.RECORD_READ,
    Permission.RECORD_EXPORT,
    Permission.METRICS_READ,
    Permission.CONTENT_READ,
}

_VIEWER: set[Permission] = {
    Permission.ORG_READ,
    Permission.USER_READ,
    Permission.CUSTOMER_READ,
    Permission.LEAD_READ,
    Permission.PARCEL_READ,
    Permission.PRESCRIPTION_READ,
    Permission.CATALOG_READ,
    Permission.JOB_READ,
    Permission.RECORD_READ,
    Permission.INCIDENT_READ,
    Permission.METRICS_READ,
    Permission.CONTENT_READ,
}

ROLE_PERMISSIONS: dict[UserRole, set[Permission]] = {
    UserRole.SUPERADMIN: _ALL,
    UserRole.ORG_ADMIN: _ORG_ADMIN,
    UserRole.OPERATOR: _OPERATOR,
    UserRole.CLIENT: _CLIENT,
    UserRole.VIEWER: _VIEWER,
}


def has_permission(role: UserRole, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, set())


def assert_permission(role: UserRole, permission: Permission) -> None:
    if not has_permission(role, permission):
        raise PermissionDeniedError(
            f"El rol {role.value} no permite la acción '{permission.value}'.",
            details={"required_permission": permission.value, "role": role.value},
        )


def permissions_for(role: UserRole) -> list[str]:
    return sorted(p.value for p in ROLE_PERMISSIONS.get(role, set()))
