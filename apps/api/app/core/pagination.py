"""Offset pagination helpers shared by every list endpoint."""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

T = TypeVar("T")


class PageParams:
    """Common list query parameters: paging, sorting and free-text search."""

    def __init__(
        self,
        page: int = Query(1, ge=1, description="1-based page number"),
        page_size: int = Query(25, ge=1, le=200, description="Items per page"),
        sort: str | None = Query(None, description="Field name; prefix with '-' for descending"),
        q: str | None = Query(None, max_length=200, description="Free-text search"),
    ) -> None:
        self.page = page
        self.page_size = page_size
        self.sort = sort
        self.q = q.strip() if q else None

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int

    @classmethod
    def build(cls, items: list[T], total: int, params: PageParams) -> Page[T]:
        pages = (total + params.page_size - 1) // params.page_size if params.page_size else 0
        return cls(
            items=items,
            total=total,
            page=params.page,
            page_size=params.page_size,
            pages=max(pages, 1) if total else 0,
        )


def apply_sort(stmt: Select[Any], model: Any, sort: str | None, default: str) -> Select[Any]:
    """Apply `?sort=field` / `?sort=-field`, falling back to a safe default."""
    raw = sort or default
    descending = raw.startswith("-")
    field = raw.lstrip("-")
    column = getattr(model, field, None)
    if column is None:
        column = getattr(model, default.lstrip("-"))
        descending = default.startswith("-")
    return stmt.order_by(column.desc() if descending else column.asc())


def paginate(db: Session, stmt: Select[Any], params: PageParams) -> tuple[list[Any], int]:
    """Execute a count query and the paged query, returning (rows, total)."""
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = db.execute(count_stmt).scalar_one()
    rows = db.execute(stmt.offset(params.offset).limit(params.page_size)).scalars().unique().all()
    return list(rows), int(total)
