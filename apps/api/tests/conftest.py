"""Test fixtures.

Each test runs against a throwaway database created from the SQLAlchemy
metadata, so tests never touch the development data.
"""

from __future__ import annotations

import os
import tempfile
import uuid
from collections.abc import Generator, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("EMAIL_ENABLED", "false")
os.environ.setdefault("TURNSTILE_ENABLED", "false")
# Every test authenticates from the same client address; the production limits
# would otherwise lock the suite out after a handful of logins.
os.environ.setdefault("RATE_LIMIT_LOGIN_PER_MINUTE", "10000")
os.environ.setdefault("RATE_LIMIT_PUBLIC_FORM_PER_HOUR", "10000")
# Force the local-filesystem storage backend: tests must not need MinIO/S3.
os.environ["S3_ENDPOINT_URL"] = ""
os.environ["S3_ACCESS_KEY"] = ""
os.environ["S3_SECRET_KEY"] = ""
os.environ["LOCAL_STORAGE_DIR"] = tempfile.mkdtemp(prefix="agrodron-test-storage-")

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models.catalog import Drone, Product
from app.models.crm import Customer
from app.models.enums import (
    DoseUnit,
    DroneStatus,
    UserRole,
    UserStatus,
)
from app.models.identity import OperatorProfile, Organization, User
from app.models.parcel import Parcel
from app.services import geo

TEST_DB = f"agrodron_test_{uuid.uuid4().hex[:8]}"
ADMIN_URL = settings.sqlalchemy_url.rsplit("/", 1)[0] + "/postgres"
TEST_URL = settings.sqlalchemy_url.rsplit("/", 1)[0] + f"/{TEST_DB}"
PASSWORD = "TestPass123!"


def _polygon(lat: float, lon: float, size: float = 0.004) -> dict:
    half = size / 2
    ring = [
        [lon - half, lat - half],
        [lon + half, lat - half],
        [lon + half, lat + half],
        [lon - half, lat + half],
        [lon - half, lat - half],
    ]
    return {"type": "Polygon", "coordinates": [ring]}


@pytest.fixture(scope="session")
def engine() -> Iterator:
    admin_engine = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB}"'))
        connection.execute(text(f'CREATE DATABASE "{TEST_DB}"'))
    admin_engine.dispose()

    test_engine = create_engine(TEST_URL)
    with test_engine.connect() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        connection.commit()

    import app.models  # noqa: F401 - register tables

    Base.metadata.create_all(test_engine)
    yield test_engine

    test_engine.dispose()
    admin_engine = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as connection:
        connection.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                f"WHERE datname = '{TEST_DB}'"
            )
        )
        connection.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB}"'))
    admin_engine.dispose()


@pytest.fixture(autouse=True)
def _reset_rate_limits() -> Iterator[None]:
    """Rate-limit buckets are process-global; clear them between tests."""
    from app.services import ratelimit

    ratelimit._local_buckets.clear()
    yield
    ratelimit._local_buckets.clear()


@pytest.fixture
def db(engine) -> Generator[Session, None, None]:
    """A clean database per test: truncate everything, then hand over a session."""
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = factory()

    tables = ", ".join(f'"{t.name}"' for t in reversed(Base.metadata.sorted_tables))
    session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    session.commit()

    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def client(db: Session) -> Generator[TestClient, None, None]:
    def _override() -> Generator[Session, None, None]:
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# --------------------------------------------------------------------- factories
def make_organization(db: Session, name: str = "Org Uno", slug: str = "org-uno") -> Organization:
    organization = Organization(
        name=name, slug=slug, wind_speed_limit_ms=4.0, job_code_prefix="JOB"
    )
    db.add(organization)
    db.flush()
    return organization


def make_user(
    db: Session,
    organization: Organization,
    role: UserRole,
    email: str,
    customer: Customer | None = None,
    licence_valid: bool = True,
) -> User:
    from datetime import date, timedelta

    user = User(
        organization_id=organization.id,
        customer_id=customer.id if customer else None,
        email=email,
        full_name=email.split("@")[0].title(),
        role=role,
        status=UserStatus.ACTIVE,
        is_email_verified=True,
        hashed_password=hash_password(PASSWORD),
    )
    db.add(user)
    db.flush()

    if role == UserRole.OPERATOR:
        db.add(
            OperatorProfile(
                user_id=user.id,
                licence_number="ROPO-TEST-0001",
                licence_expiry=date.today() + timedelta(days=365 if licence_valid else -10),
            )
        )
        db.flush()
    return user


def make_customer(db: Session, organization: Organization, name: str = "Cliente Uno") -> Customer:
    customer = Customer(organization_id=organization.id, name=name)
    db.add(customer)
    db.flush()
    return customer


def make_parcel(
    db: Session,
    organization: Organization,
    customer: Customer | None = None,
    name: str = "Parcela Test",
    lat: float = 41.61,
    lon: float = 0.62,
) -> Parcel:
    polygon = geo.validate_polygon(_polygon(lat, lon))
    parcel = Parcel(
        organization_id=organization.id,
        customer_id=customer.id if customer else None,
        name=name,
        geometry=geo.to_db(polygon),
        centroid=geo.centroid_of(polygon),
        area_ha=geo.area_hectares(polygon),
        crop_type="Maíz",
        municipality="Lleida",
        province="Lleida",
    )
    db.add(parcel)
    db.flush()
    return parcel


def make_product(
    db: Session, organization: Organization, crops: list[str] | None = None
) -> Product:
    product = Product(
        organization_id=organization.id,
        commercial_name="Producto Test",
        active_ingredient="Materia activa test",
        registration_number="ES-TEST-001",
        authorized_crops=crops if crops is not None else ["Maíz"],
        min_dose=1.0,
        max_dose=3.0,
        dose_unit=DoseUnit.L_HA,
        pre_harvest_interval_days=14,
        reentry_interval_hours=24,
        aerial_application_allowed=True,
    )
    db.add(product)
    db.flush()
    return product


def make_drone(db: Session, organization: Organization) -> Drone:
    drone = Drone(
        organization_id=organization.id,
        name="Dron Test",
        model="Agras T40",
        serial_number="TEST-0001",
        registration_number="EC-UAS-TEST",
        tank_capacity_l=40.0,
        status=DroneStatus.AVAILABLE,
    )
    db.add(drone)
    db.flush()
    return drone


def login(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, str]:
    """Authenticate and return the headers needed for mutating requests."""
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    body = response.json()
    return {
        "Authorization": f"Bearer {body['access_token']}",
        "X-CSRF-Token": body["csrf_token"],
    }


@pytest.fixture
def world(db: Session) -> dict:
    """Two isolated organizations — the fixture every tenancy test builds on."""
    org_a = make_organization(db, "Org A", "org-a")
    org_b = make_organization(db, "Org B", "org-b")

    customer_a1 = make_customer(db, org_a, "Cliente A1")
    customer_a2 = make_customer(db, org_a, "Cliente A2")
    customer_b1 = make_customer(db, org_b, "Cliente B1")

    data = {
        "org_a": org_a,
        "org_b": org_b,
        "customer_a1": customer_a1,
        "customer_a2": customer_a2,
        "customer_b1": customer_b1,
        "admin_a": make_user(db, org_a, UserRole.ORG_ADMIN, "admin.a@test.example"),
        "operator_a": make_user(db, org_a, UserRole.OPERATOR, "operador.a@test.example"),
        "viewer_a": make_user(db, org_a, UserRole.VIEWER, "consulta.a@test.example"),
        "client_a1": make_user(
            db, org_a, UserRole.CLIENT, "cliente.a1@test.example", customer=customer_a1
        ),
        "admin_b": make_user(db, org_b, UserRole.ORG_ADMIN, "admin.b@test.example"),
        "parcel_a1": make_parcel(db, org_a, customer_a1, "Parcela A1"),
        "parcel_a2": make_parcel(db, org_a, customer_a2, "Parcela A2", lat=41.65),
        "parcel_b1": make_parcel(db, org_b, customer_b1, "Parcela B1", lat=41.70),
        "product_a": make_product(db, org_a),
        "drone_a": make_drone(db, org_a),
    }
    db.commit()
    return data
