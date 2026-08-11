"""SQLAlchemy models. Importing this package registers every table on Base."""

from app.models.catalog import Drone, MaintenanceWindow, Product
from app.models.compliance import TreatmentRecord
from app.models.content import GalleryItem, Service, Testimonial
from app.models.crm import Customer, Lead, LeadNote
from app.models.identity import (
    AuditLog,
    Invitation,
    Notification,
    OperatorProfile,
    Organization,
    PasswordResetToken,
    RefreshToken,
    SavedView,
    User,
)
from app.models.job import Flight, Incident, Job, JobAttachment, JobEvent, TrackPoint
from app.models.parcel import (
    ImportJob,
    Parcel,
    ParcelAttachment,
    ParcelGeometryHistory,
    ParcelZone,
)
from app.models.prescription import PrescriptionMap, PrescriptionZone

__all__ = [
    "AuditLog",
    "Customer",
    "Drone",
    "Flight",
    "GalleryItem",
    "ImportJob",
    "Incident",
    "Invitation",
    "Job",
    "JobAttachment",
    "JobEvent",
    "Lead",
    "LeadNote",
    "MaintenanceWindow",
    "Notification",
    "OperatorProfile",
    "Organization",
    "Parcel",
    "ParcelAttachment",
    "ParcelGeometryHistory",
    "ParcelZone",
    "PasswordResetToken",
    "PrescriptionMap",
    "PrescriptionZone",
    "Product",
    "RefreshToken",
    "SavedView",
    "Service",
    "Testimonial",
    "TrackPoint",
    "TreatmentRecord",
    "User",
]
