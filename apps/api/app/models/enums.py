"""Domain enumerations. Stored as native strings for readable database rows."""

from __future__ import annotations

from enum import StrEnum


class UserRole(StrEnum):
    SUPERADMIN = "SUPERADMIN"  # platform operator, cross-tenant
    ORG_ADMIN = "ORG_ADMIN"  # customer-company administrator
    OPERATOR = "OPERATOR"  # drone pilot
    CLIENT = "CLIENT"  # farmer, scoped to their own Customer record
    VIEWER = "VIEWER"  # read-only staff

    @property
    def is_staff(self) -> bool:
        return self in {UserRole.SUPERADMIN, UserRole.ORG_ADMIN, UserRole.OPERATOR, UserRole.VIEWER}


class UserStatus(StrEnum):
    INVITED = "INVITED"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"


class LeadStatus(StrEnum):
    NEW = "NEW"
    CONTACTED = "CONTACTED"
    QUOTED = "QUOTED"
    WON = "WON"
    LOST = "LOST"


class ContactMethod(StrEnum):
    EMAIL = "EMAIL"
    PHONE = "PHONE"
    WHATSAPP = "WHATSAPP"


class ParcelStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    ARCHIVED = "ARCHIVED"


class IrrigationType(StrEnum):
    RAINFED = "RAINFED"
    DRIP = "DRIP"
    SPRINKLER = "SPRINKLER"
    FLOOD = "FLOOD"
    PIVOT = "PIVOT"


class ZoneKind(StrEnum):
    BUFFER = "BUFFER"  # regulatory setback (watercourse, dwelling, road)
    EXCLUSION = "EXCLUSION"  # never spray
    MANAGEMENT = "MANAGEMENT"  # agronomic sub-zone


class PrescriptionStatus(StrEnum):
    DRAFT = "DRAFT"
    PARSING = "PARSING"
    READY = "READY"
    FAILED = "FAILED"


class PrescriptionSourceFormat(StrEnum):
    GEOJSON = "GEOJSON"
    SHAPEFILE = "SHAPEFILE"
    KML = "KML"
    GEOTIFF = "GEOTIFF"
    ISOXML = "ISOXML"
    MANUAL = "MANUAL"


class RateUnit(StrEnum):
    L_HA = "L_HA"
    KG_HA = "KG_HA"


class DoseUnit(StrEnum):
    L_HA = "L_HA"
    KG_HA = "KG_HA"
    ML_HA = "ML_HA"
    G_HA = "G_HA"
    PCT = "PCT"


class HazardClass(StrEnum):
    NONE = "NONE"
    XI = "XI"  # irritant
    XN = "XN"  # harmful
    T = "T"  # toxic
    TPLUS = "TPLUS"  # very toxic
    N = "N"  # dangerous for the environment


class DroneStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    IN_USE = "IN_USE"
    MAINTENANCE = "MAINTENANCE"
    RETIRED = "RETIRED"


class ServiceType(StrEnum):
    HERBICIDE = "HERBICIDE"
    FUNGICIDE = "FUNGICIDE"
    INSECTICIDE = "INSECTICIDE"
    FERTILIZER = "FERTILIZER"
    BIOLOGICAL = "BIOLOGICAL"
    SEEDING = "SEEDING"
    MAPPING = "MAPPING"
    OTHER = "OTHER"


class JobStatus(StrEnum):
    DRAFT = "DRAFT"
    SCHEDULED = "SCHEDULED"
    IN_PROGRESS = "IN_PROGRESS"
    ON_HOLD = "ON_HOLD"
    COMPLETED = "COMPLETED"
    VERIFIED = "VERIFIED"
    CANCELLED = "CANCELLED"

    @property
    def is_terminal(self) -> bool:
        return self in {JobStatus.VERIFIED, JobStatus.CANCELLED}

    @property
    def is_legally_locked(self) -> bool:
        """Completed work is evidence; it may never be deleted."""
        return self in {JobStatus.COMPLETED, JobStatus.VERIFIED}


class JobPriority(StrEnum):
    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"
    URGENT = "URGENT"


class CancelReason(StrEnum):
    WEATHER = "WEATHER"
    EQUIPMENT = "EQUIPMENT"
    ACCESS = "ACCESS"
    CLIENT_REQUEST = "CLIENT_REQUEST"
    OPERATOR_UNAVAILABLE = "OPERATOR_UNAVAILABLE"
    REGULATORY = "REGULATORY"
    OTHER = "OTHER"


class IncidentKind(StrEnum):
    EQUIPMENT_FAILURE = "EQUIPMENT_FAILURE"
    WEATHER = "WEATHER"
    DRIFT = "DRIFT"
    SPILL = "SPILL"
    THIRD_PARTY = "THIRD_PARTY"
    INJURY = "INJURY"
    OTHER = "OTHER"


class IncidentSeverity(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class AttachmentKind(StrEnum):
    BEFORE = "BEFORE"
    DURING = "DURING"
    AFTER = "AFTER"
    DOCUMENT = "DOCUMENT"
    SIGNATURE = "SIGNATURE"
    SOIL_ANALYSIS = "SOIL_ANALYSIS"
    OTHER = "OTHER"


class MediaType(StrEnum):
    IMAGE = "IMAGE"
    VIDEO = "VIDEO"


class NotificationKind(StrEnum):
    JOB_ASSIGNED = "JOB_ASSIGNED"
    JOB_STARTED = "JOB_STARTED"
    JOB_COMPLETED = "JOB_COMPLETED"
    JOB_CANCELLED = "JOB_CANCELLED"
    JOB_OVERDUE = "JOB_OVERDUE"
    LEAD_RECEIVED = "LEAD_RECEIVED"
    LICENCE_EXPIRING = "LICENCE_EXPIRING"
    MAINTENANCE_DUE = "MAINTENANCE_DUE"
    PRESCRIPTION_READY = "PRESCRIPTION_READY"
    PRESCRIPTION_FAILED = "PRESCRIPTION_FAILED"
    RECORD_UNSIGNED = "RECORD_UNSIGNED"


class ImportStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class AuditAction(StrEnum):
    LOGIN = "LOGIN"
    LOGIN_FAILED = "LOGIN_FAILED"
    LOGOUT = "LOGOUT"
    PASSWORD_RESET = "PASSWORD_RESET"
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    RESTORE = "RESTORE"
    ROLE_CHANGE = "ROLE_CHANGE"
    STATUS_CHANGE = "STATUS_CHANGE"
    EXPORT = "EXPORT"
    SIGN = "SIGN"
