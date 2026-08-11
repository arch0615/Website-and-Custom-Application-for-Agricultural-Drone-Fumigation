"""v1 API surface — one router per bounded context."""

from fastapi import APIRouter

from app.api.v1 import (
    auth,
    catalog,
    customers,
    jobs,
    leads,
    metrics,
    misc,
    organizations,
    parcels,
    prescriptions,
    public,
    records,
    users,
)

api_router = APIRouter()

# Unauthenticated
api_router.include_router(public.public_router)

# Identity and tenancy
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(users.router)
api_router.include_router(customers.router)
api_router.include_router(leads.router)

# Operations
api_router.include_router(parcels.router)
api_router.include_router(prescriptions.router)
api_router.include_router(catalog.router)
api_router.include_router(jobs.router)
api_router.include_router(records.router)

# Supporting
api_router.include_router(metrics.router)
api_router.include_router(public.content_router)
api_router.include_router(misc.upload_router)
api_router.include_router(misc.notification_router)
api_router.include_router(misc.view_router)
api_router.include_router(misc.incident_router)
api_router.include_router(misc.audit_router)

__all__ = ["api_router"]
