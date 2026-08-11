"""Audit trail and in-app notification writers."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models.enums import AuditAction, NotificationKind
from app.models.identity import AuditLog, Notification, User


def record(
    db: Session,
    *,
    action: AuditAction,
    organization_id: uuid.UUID | None = None,
    user: User | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    summary: str | None = None,
    data: dict[str, Any] | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        organization_id=organization_id or (user.organization_id if user else None),
        user_id=user.id if user else None,
        user_email=user.email if user else None,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        summary=summary,
        data=data or {},
        ip_address=ip_address,
        user_agent=(user_agent or "")[:400] or None,
        created_at=utcnow(),
    )
    db.add(entry)
    return entry


def notify(
    db: Session,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    kind: NotificationKind,
    title: str,
    body: str | None = None,
    link: str | None = None,
) -> Notification:
    notification = Notification(
        organization_id=organization_id,
        user_id=user_id,
        kind=kind,
        title=title,
        body=body,
        link=link,
        created_at=utcnow(),
    )
    db.add(notification)
    return notification


def notify_many(
    db: Session,
    *,
    organization_id: uuid.UUID,
    user_ids: list[uuid.UUID],
    kind: NotificationKind,
    title: str,
    body: str | None = None,
    link: str | None = None,
) -> None:
    for user_id in dict.fromkeys(user_ids):
        notify(
            db,
            organization_id=organization_id,
            user_id=user_id,
            kind=kind,
            title=title,
            body=body,
            link=link,
        )


def diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Field-level change set, small enough to store on every update."""
    changes: dict[str, Any] = {}
    for key, new_value in after.items():
        old_value = before.get(key)
        if old_value != new_value:
            changes[key] = {"from": old_value, "to": new_value}
    return changes
