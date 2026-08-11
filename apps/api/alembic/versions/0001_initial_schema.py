"""Initial schema.

Creates every table from the SQLAlchemy metadata after enabling PostGIS, then
adds the spatial and trigram indexes that the list/map queries depend on.

Revision ID: 0001
Revises:
Create Date: 2026-08-08
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SPATIAL_INDEXES = [
    ("ix_parcels_geometry", "parcels", "geometry"),
    ("ix_parcels_centroid", "parcels", "centroid"),
    ("ix_parcel_zones_geometry", "parcel_zones", "geometry"),
    ("ix_prescription_zones_geometry", "prescription_zones", "geometry"),
    ("ix_track_points_geom", "track_points", "geom"),
]

TRIGRAM_INDEXES = [
    ("ix_parcels_name_trgm", "parcels", "name"),
    ("ix_parcels_cadastral_trgm", "parcels", "cadastral_ref"),
    ("ix_customers_name_trgm", "customers", "name"),
    ("ix_jobs_code_trgm", "jobs", "code"),
    ("ix_products_name_trgm", "products", "commercial_name"),
]


def upgrade() -> None:
    # Extensions must exist before any geometry column is created.
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    from app.core.database import Base
    import app.models  # noqa: F401 - registers the tables

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    for name, table, column in SPATIAL_INDEXES:
        op.execute(
            f"CREATE INDEX IF NOT EXISTS {name} ON {table} USING GIST ({column})"
        )

    # Trigram indexes make the ILIKE '%term%' searches on list screens fast.
    for name, table, column in TRIGRAM_INDEXES:
        op.execute(
            f"CREATE INDEX IF NOT EXISTS {name} ON {table} USING GIN ({column} gin_trgm_ops)"
        )

    # Partial indexes for the two hottest filtered reads.
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_jobs_open ON jobs (organization_id, scheduled_start) "
        "WHERE deleted_at IS NULL AND status IN ('DRAFT','SCHEDULED','IN_PROGRESS','ON_HOLD')"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_treatment_records_unsigned "
        "ON treatment_records (organization_id, start_at) "
        "WHERE signed_at IS NULL AND superseded_at IS NULL"
    )


def downgrade() -> None:
    from app.core.database import Base
    import app.models  # noqa: F401

    for name, _table, _column in [*SPATIAL_INDEXES, *TRIGRAM_INDEXES]:
        op.execute(f"DROP INDEX IF EXISTS {name}")
    op.execute("DROP INDEX IF EXISTS ix_jobs_open")
    op.execute("DROP INDEX IF EXISTS ix_treatment_records_unsigned")

    Base.metadata.drop_all(bind=op.get_bind())
