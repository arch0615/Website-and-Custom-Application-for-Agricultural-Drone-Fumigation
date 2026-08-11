"""Idempotent demo seed: `python -m app.seed`.

Creates one organization with realistic Spanish agricultural data so the whole
application — site content, parcels, prescriptions, jobs, register — can be
demonstrated immediately after `make up`.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

from slugify import slugify
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal, utcnow
from app.core.logging import configure_logging, get_logger
from app.core.security import hash_password
from app.models.catalog import Drone, Product
from app.models.content import GalleryItem, Service, Testimonial
from app.models.crm import Customer, Lead
from app.models.enums import (
    CancelReason,
    ContactMethod,
    DoseUnit,
    DroneStatus,
    HazardClass,
    IrrigationType,
    JobPriority,
    JobStatus,
    LeadStatus,
    MediaType,
    PrescriptionSourceFormat,
    PrescriptionStatus,
    RateUnit,
    ServiceType,
    UserRole,
    UserStatus,
    ZoneKind,
)
from app.models.identity import OperatorProfile, Organization, User
from app.models.job import Job, JobEvent
from app.models.parcel import Parcel, ParcelZone
from app.models.prescription import PrescriptionMap, PrescriptionZone
from app.services import compliance, geo

logger = get_logger(__name__)
random.seed(42)

DEMO_PASSWORD = "Demo1234!"

# Plots around Lleida / Los Monegros — real agricultural geography.
PARCEL_SEEDS = [
    ("La Plana Alta", "PL-001", "Maíz", "Pioneer P1570", 0.55, 41.6180, 0.6210, "Lleida", "Lleida"),
    ("Camí de Sucs", "PL-002", "Trigo", "Arthur Nick", 0.42, 41.6420, 0.5480, "Lleida", "Lleida"),
    ("Els Ametllers", "PL-003", "Almendro", "Soleta", 0.28, 41.5890, 0.6740, "Alcarràs", "Lleida"),
    (
        "Finca Ribera",
        "PL-004",
        "Alfalfa",
        "Aragón",
        0.61,
        41.6710,
        0.5930,
        "Torrefarrera",
        "Lleida",
    ),
    ("Secà del Nord", "PL-005", "Cebada", "Meseta", 0.37, 41.7020, 0.6350, "Alguaire", "Lleida"),
    (
        "Horta Vella",
        "PL-006",
        "Fruta de hueso",
        "Big Top",
        0.19,
        41.6050,
        0.6480,
        "Lleida",
        "Lleida",
    ),
    (
        "Pla de Monegre",
        "PL-007",
        "Maíz",
        "Dekalb DKC6795",
        0.72,
        41.5620,
        0.7120,
        "Sudanell",
        "Lleida",
    ),
    ("Vinya del Tossal", "PL-008", "Viña", "Macabeo", 0.24, 41.7340, 0.5210, "Almenar", "Lleida"),
]

PRODUCT_SEEDS = [
    (
        "Glifosato 36% SL",
        "Glifosato 36% p/v",
        "ES-00123",
        "Herbicida Ibérica",
        ["Maíz", "Trigo", "Cebada", "Alfalfa"],
        ["Malas hierbas anuales"],
        1.5,
        4.0,
        DoseUnit.L_HA,
        21,
        24,
        10.0,
        HazardClass.N,
    ),
    (
        "Azoxistrobina 25% SC",
        "Azoxistrobina 25% p/v",
        "ES-00456",
        "Fungisa",
        ["Maíz", "Trigo", "Cebada"],
        ["Roya", "Helmintosporiosis"],
        0.8,
        1.2,
        DoseUnit.L_HA,
        35,
        24,
        15.0,
        HazardClass.XN,
    ),
    (
        "Lambda-cihalotrin 10% CS",
        "Lambda-cihalotrin 10% p/v",
        "ES-00789",
        "Insectisa",
        ["Maíz", "Alfalfa", "Almendro"],
        ["Pulgón", "Trips", "Barrenador"],
        0.05,
        0.15,
        DoseUnit.L_HA,
        14,
        48,
        20.0,
        HazardClass.T,
    ),
    (
        "Bioestimulante Algas Plus",
        "Extracto de algas 20%",
        "ES-01011",
        "BioCampo",
        [],
        ["Estrés hídrico"],
        2.0,
        5.0,
        DoseUnit.L_HA,
        0,
        0,
        5.0,
        HazardClass.NONE,
    ),
    (
        "Abono foliar NPK 20-20-20",
        "NPK 20-20-20",
        "ES-01213",
        "NutriAgro",
        [],
        [],
        3.0,
        8.0,
        DoseUnit.KG_HA,
        0,
        0,
        5.0,
        HazardClass.NONE,
    ),
]

DRONE_SEEDS = [
    (
        "Agras T40 · Unidad 1",
        "DJI",
        "Agras T40",
        "T40-2024-0091",
        "EC-UAS-0451",
        40.0,
        11.0,
        18,
        12.0,
    ),
    (
        "Agras T30 · Unidad 2",
        "DJI",
        "Agras T30",
        "T30-2023-0412",
        "EC-UAS-0288",
        30.0,
        9.0,
        20,
        8.0,
    ),
    ("XAG P100 Pro", "XAG", "P100 Pro", "P100-2024-1177", "EC-UAS-0612", 50.0, 10.0, 15, 16.0),
]

SERVICE_SEEDS = [
    (
        "Tratamientos herbicidas",
        ServiceType.HERBICIDE,
        "leaf",
        "Aplicación selectiva de herbicidas con dosis variable, sin compactar el suelo ni dañar el cultivo.",
        ["Maíz", "Trigo", "Cebada", "Alfalfa"],
        [
            "Sin compactación del suelo",
            "Acceso a parcelas encharcadas",
            "Ahorro de hasta un 30% de producto",
            "Trazabilidad completa de cada aplicación",
        ],
        28.0,
        "€/ha",
    ),
    (
        "Tratamientos fungicidas",
        ServiceType.FUNGICIDE,
        "shield",
        "Cobertura homogénea en momentos críticos del cultivo, incluso con el terreno impracticable.",
        ["Maíz", "Trigo", "Fruta de hueso", "Viña"],
        [
            "Intervención inmediata tras la lluvia",
            "Cobertura uniforme del dosel",
            "Menor deriva que la pulverización convencional",
        ],
        32.0,
        "€/ha",
    ),
    (
        "Control de plagas",
        ServiceType.INSECTICIDE,
        "bug",
        "Aplicación de insecticidas y sueltas de fauna auxiliar con precisión centimétrica.",
        ["Maíz", "Alfalfa", "Almendro"],
        [
            "Actuación rápida ante focos",
            "Respeto de bandas de seguridad",
            "Registro automático para el cuaderno de campo",
        ],
        30.0,
        "€/ha",
    ),
    (
        "Abonado foliar y bioestimulantes",
        ServiceType.FERTILIZER,
        "sprout",
        "Nutrición foliar dirigida a partir de mapas de vigor y prescripción variable.",
        ["Maíz", "Trigo", "Fruta de hueso"],
        [
            "Dosificación por zonas",
            "Mejor aprovechamiento del insumo",
            "Integración con mapas de prescripción",
        ],
        26.0,
        "€/ha",
    ),
    (
        "Mapeo y diagnóstico",
        ServiceType.MAPPING,
        "map",
        "Vuelos multiespectrales para generar mapas de vigor y prescripciones de dosis variable.",
        [],
        [
            "Índices NDVI y NDRE",
            "Mapas de prescripción listos para el dron",
            "Informe agronómico incluido",
        ],
        12.0,
        "€/ha",
    ),
]

GALLERY_SEEDS = [
    ("Tratamiento en maíz al amanecer", MediaType.IMAGE, ServiceType.HERBICIDE, "Maíz", "Lleida"),
    ("Vuelo sobre parcela encharcada", MediaType.IMAGE, ServiceType.FUNGICIDE, "Trigo", "Lleida"),
    ("Carga de depósito en campo", MediaType.IMAGE, ServiceType.INSECTICIDE, "Alfalfa", "Lleida"),
    ("Mapa de prescripción aplicado", MediaType.IMAGE, ServiceType.MAPPING, "Maíz", "Huesca"),
    ("Almendros en floración", MediaType.IMAGE, ServiceType.FUNGICIDE, "Almendro", "Lleida"),
    ("Resumen de campaña 2026", MediaType.VIDEO, ServiceType.HERBICIDE, "Maíz", "Lleida"),
    (
        "Cómo trabajamos: de la parcela al informe",
        MediaType.VIDEO,
        ServiceType.MAPPING,
        None,
        "Lleida",
    ),
]

TESTIMONIAL_SEEDS = [
    (
        "Jordi Bosch",
        "Agricultor · 180 ha de maíz",
        "Entraron a tratar cuando el tractor no podía pisar la parcela. Salvaron la campaña.",
        5,
    ),
    (
        "Marta Solé",
        "Cooperativa Agrària del Segrià",
        "El registro de tratamientos se genera solo. La última inspección se resolvió en diez minutos.",
        5,
    ),
    (
        "Antonio Ferrer",
        "Explotación familiar · Almendro",
        "Ahorro claro en producto y un trato cercano. Repetimos cada temporada.",
        4,
    ),
]


def _polygon_around(lat: float, lon: float, size_deg: float) -> dict:
    """A slightly irregular quadrilateral — real plots are never perfect rectangles."""
    jitter = lambda: random.uniform(-0.15, 0.15) * size_deg  # noqa: E731
    half = size_deg / 2
    ring = [
        [lon - half + jitter(), lat - half + jitter()],
        [lon + half + jitter(), lat - half + jitter()],
        [lon + half + jitter(), lat + half + jitter()],
        [lon - half + jitter(), lat + half + jitter()],
    ]
    ring.append(ring[0])
    return {"type": "Polygon", "coordinates": [ring]}


def _get_or_create_organization(db: Session) -> Organization:
    organization = db.execute(
        select(Organization).where(Organization.slug == "agrodron-lleida")
    ).scalar_one_or_none()
    if organization:
        return organization

    organization = Organization(
        name="AgroDron Lleida",
        slug="agrodron-lleida",
        tax_id="B12345678",
        email="info@agrodron.example",
        phone="+34 973 000 000",
        address="Polígon Industrial El Segre, Nau 14",
        city="Lleida",
        province="Lleida",
        postal_code="25191",
        timezone=settings.DEFAULT_TIMEZONE,
        job_code_prefix="JOB",
        wind_speed_limit_ms=4.0,
        default_buffer_distance_m=10.0,
    )
    db.add(organization)
    db.flush()
    return organization


def _create_users(db: Session, organization: Organization) -> dict[str, User]:
    specs = [
        ("admin@agrodron.example", "Núria Camps", UserRole.ORG_ADMIN, None),
        (
            "operador@agrodron.example",
            "Marc Puig",
            UserRole.OPERATOR,
            ("ROPO-2019-4471", date.today() + timedelta(days=420)),
        ),
        (
            "operador2@agrodron.example",
            "Laia Bertran",
            UserRole.OPERATOR,
            ("ROPO-2021-8823", date.today() + timedelta(days=25)),
        ),  # expiring: exercises the alert
        ("consulta@agrodron.example", "Pau Riera", UserRole.VIEWER, None),
    ]
    users: dict[str, User] = {}

    for email_address, full_name, role, licence in specs:
        user = db.execute(select(User).where(User.email == email_address)).scalar_one_or_none()
        if user is None:
            user = User(
                organization_id=organization.id,
                email=email_address,
                full_name=full_name,
                role=role,
                status=UserStatus.ACTIVE,
                is_email_verified=True,
                hashed_password=hash_password(DEMO_PASSWORD),
                phone="+34 600 000 000",
            )
            db.add(user)
            db.flush()
            if licence:
                db.add(
                    OperatorProfile(
                        user_id=user.id,
                        licence_number=licence[0],
                        licence_expiry=licence[1],
                        ropo_level="Cualificado",
                        uas_licence_number=f"UAS-{licence[0][-4:]}",
                        uas_licence_expiry=licence[1],
                        authorized_drone_models=["Agras T40", "Agras T30", "P100 Pro"],
                    )
                )
        users[role.value if role != UserRole.OPERATOR else email_address] = user

    superadmin = db.execute(
        select(User).where(User.email == settings.FIRST_SUPERADMIN_EMAIL)
    ).scalar_one_or_none()
    if superadmin is None:
        db.add(
            User(
                organization_id=organization.id,
                email=settings.FIRST_SUPERADMIN_EMAIL,
                full_name="Administrador de plataforma",
                role=UserRole.SUPERADMIN,
                status=UserStatus.ACTIVE,
                is_email_verified=True,
                hashed_password=hash_password(settings.FIRST_SUPERADMIN_PASSWORD),
            )
        )

    db.flush()
    return users


def _create_customers(db: Session, organization: Organization) -> list[Customer]:
    specs = [
        (
            "Cooperativa Agrària del Segrià",
            "COOP-01",
            "F25123456",
            "Marta Solé",
            "marta@coopsegria.example",
            "Lleida",
        ),
        (
            "Explotacions Bosch SL",
            "BOSCH-01",
            "B25654321",
            "Jordi Bosch",
            "jordi@bosch.example",
            "Alcarràs",
        ),
        (
            "Finca Ferrer",
            "FERRER-01",
            "25789456X",
            "Antonio Ferrer",
            "antonio@ferrer.example",
            "Almenar",
        ),
    ]
    customers: list[Customer] = []
    for name, code, tax_id, contact, contact_email, municipality in specs:
        customer = db.execute(
            select(Customer).where(
                Customer.organization_id == organization.id, Customer.code == code
            )
        ).scalar_one_or_none()
        if customer is None:
            customer = Customer(
                organization_id=organization.id,
                name=name,
                code=code,
                tax_id=tax_id,
                contact_name=contact,
                email=contact_email,
                phone="+34 973 111 222",
                municipality=municipality,
                province="Lleida",
            )
            db.add(customer)
            db.flush()
        customers.append(customer)

    # One client login, pinned to the first customer.
    client = db.execute(
        select(User).where(User.email == "cliente@coopsegria.example")
    ).scalar_one_or_none()
    if client is None:
        db.add(
            User(
                organization_id=organization.id,
                customer_id=customers[0].id,
                email="cliente@coopsegria.example",
                full_name="Marta Solé",
                role=UserRole.CLIENT,
                status=UserStatus.ACTIVE,
                is_email_verified=True,
                hashed_password=hash_password(DEMO_PASSWORD),
            )
        )
        db.flush()

    return customers


def _create_catalog(db: Session, organization: Organization) -> tuple[list[Product], list[Drone]]:
    products: list[Product] = []
    for (
        name,
        ingredient,
        registration,
        manufacturer,
        crops,
        pests,
        min_dose,
        max_dose,
        unit,
        phi,
        reentry,
        buffer_m,
        hazard,
    ) in PRODUCT_SEEDS:
        product = db.execute(
            select(Product).where(
                Product.organization_id == organization.id,
                Product.registration_number == registration,
            )
        ).scalar_one_or_none()
        if product is None:
            product = Product(
                organization_id=organization.id,
                commercial_name=name,
                active_ingredient=ingredient,
                registration_number=registration,
                manufacturer=manufacturer,
                authorized_crops=crops,
                target_pests=pests,
                min_dose=min_dose,
                max_dose=max_dose,
                dose_unit=unit,
                pre_harvest_interval_days=phi,
                reentry_interval_hours=reentry,
                buffer_distance_m=buffer_m,
                hazard_class=hazard,
            )
            db.add(product)
            db.flush()
        products.append(product)

    drones: list[Drone] = []
    for name, manufacturer, model, serial, registration, tank, width, minutes, flow in DRONE_SEEDS:
        drone = db.execute(
            select(Drone).where(
                Drone.organization_id == organization.id, Drone.serial_number == serial
            )
        ).scalar_one_or_none()
        if drone is None:
            drone = Drone(
                organization_id=organization.id,
                name=name,
                manufacturer=manufacturer,
                model=model,
                serial_number=serial,
                registration_number=registration,
                tank_capacity_l=tank,
                spray_width_m=width,
                max_flight_minutes=minutes,
                flow_rate_l_min=flow,
                status=DroneStatus.AVAILABLE,
                maintenance_due_at=date.today() + timedelta(days=random.choice([-5, 45, 90])),
                insurance_expiry=date.today() + timedelta(days=200),
                total_flight_hours=round(random.uniform(40, 320), 1),
            )
            db.add(drone)
            db.flush()
        drones.append(drone)

    return products, drones


def _create_parcels(
    db: Session, organization: Organization, customers: list[Customer], admin: User
) -> list[Parcel]:
    parcels: list[Parcel] = []
    for index, (name, code, crop, variety, size, lat, lon, municipality, province) in enumerate(
        PARCEL_SEEDS
    ):
        parcel = db.execute(
            select(Parcel).where(Parcel.organization_id == organization.id, Parcel.code == code)
        ).scalar_one_or_none()
        if parcel is None:
            polygon = geo.validate_polygon(_polygon_around(lat, lon, size * 0.02))
            parcel = Parcel(
                organization_id=organization.id,
                customer_id=customers[index % len(customers)].id,
                name=name,
                code=code,
                geometry=geo.to_db(polygon),
                centroid=geo.centroid_of(polygon),
                area_ha=geo.area_hectares(polygon),
                crop_type=crop,
                crop_variety=variety,
                planting_date=date.today() - timedelta(days=random.randint(60, 150)),
                expected_harvest_date=date.today() + timedelta(days=random.randint(60, 160)),
                irrigation_type=random.choice(list(IrrigationType)),
                cadastral_ref=f"25{random.randint(100, 999)}A{random.randint(100, 999)}"
                f"{random.randint(10000, 99999)}",
                municipality=municipality,
                province=province,
                owner_name=customers[index % len(customers)].contact_name,
                tags=random.sample(["regadío", "secano", "prioritaria", "ecológica"], k=1),
                created_by_id=admin.id,
                updated_by_id=admin.id,
            )
            db.add(parcel)
            db.flush()

            # A watercourse setback on a couple of plots exercises the compliance path.
            if index % 3 == 0:
                shrunk = geo.buffer_metres(polygon, -10.0)
                buffer_ring = polygon.difference(shrunk)
                if not buffer_ring.is_empty and buffer_ring.geom_type == "Polygon":
                    db.add(
                        ParcelZone(
                            parcel_id=parcel.id,
                            kind=ZoneKind.BUFFER,
                            name="Banda de seguridad perimetral",
                            geometry=geo.to_db(buffer_ring),
                            area_ha=geo.area_hectares(buffer_ring),
                            buffer_distance_m=10.0,
                            reason="Retranqueo a curso de agua y camino público",
                        )
                    )
        parcels.append(parcel)

    db.flush()
    return parcels


def _create_prescriptions(
    db: Session, parcels: list[Parcel], admin: User
) -> dict[str, PrescriptionMap]:
    prescriptions: dict[str, PrescriptionMap] = {}
    for parcel in parcels[:5]:
        existing = db.execute(
            select(PrescriptionMap).where(PrescriptionMap.parcel_id == parcel.id)
        ).scalar_one_or_none()
        if existing:
            prescriptions[str(parcel.id)] = existing
            continue

        polygon = geo.from_db(parcel.geometry)
        if polygon is None:
            continue

        prescription = PrescriptionMap(
            organization_id=parcel.organization_id,
            parcel_id=parcel.id,
            name=f"VRA {parcel.name} · campaña {date.today().year}",
            version=1,
            source_format=PrescriptionSourceFormat.MANUAL,
            status=PrescriptionStatus.READY,
            rate_unit=RateUnit.L_HA,
            created_by_id=admin.id,
        )
        db.add(prescription)
        db.flush()

        # Split the plot into four quadrants with different rates.
        min_x, min_y, max_x, max_y = polygon.bounds
        mid_x, mid_y = (min_x + max_x) / 2, (min_y + max_y) / 2
        quadrants = [
            (min_x, min_y, mid_x, mid_y),
            (mid_x, min_y, max_x, mid_y),
            (min_x, mid_y, mid_x, max_y),
            (mid_x, mid_y, max_x, max_y),
        ]
        from shapely.geometry import box

        total_area = 0.0
        total_volume = 0.0
        rates = []
        for index, (x0, y0, x1, y1) in enumerate(quadrants):
            clipped = geo.clip_to(box(x0, y0, x1, y1), polygon)
            if clipped is None:
                continue
            rate = round(random.uniform(1.8, 3.6), 2)
            area = geo.area_hectares(clipped)
            volume = round(rate * area, 3)
            db.add(
                PrescriptionZone(
                    prescription_map_id=prescription.id,
                    zone_index=index,
                    label=f"Zona {index + 1}",
                    geometry=geo.to_db(clipped),
                    rate=rate,
                    area_ha=area,
                    volume=volume,
                )
            )
            total_area += area
            total_volume += volume
            rates.append(rate)

        prescription.zone_count = len(rates)
        prescription.covered_area_ha = round(total_area, 4)
        prescription.total_volume = round(total_volume, 2)
        prescription.min_rate = min(rates) if rates else None
        prescription.max_rate = max(rates) if rates else None
        prescription.avg_rate = round(total_volume / total_area, 3) if total_area else None
        prescription.coverage_pct = (
            round(total_area / parcel.area_ha * 100, 2) if parcel.area_ha else 0.0
        )
        db.flush()
        prescriptions[str(parcel.id)] = prescription

    return prescriptions


def _create_jobs(
    db: Session,
    organization: Organization,
    parcels: list[Parcel],
    prescriptions: dict[str, PrescriptionMap],
    products: list[Product],
    drones: list[Drone],
    operators: list[User],
    admin: User,
) -> None:
    if db.execute(select(Job).where(Job.organization_id == organization.id)).first():
        return

    now = utcnow()
    # A realistic spread: finished work, work in flight, and work still to come.
    plan = [
        (JobStatus.VERIFIED, -21),
        (JobStatus.VERIFIED, -18),
        (JobStatus.COMPLETED, -12),
        (JobStatus.COMPLETED, -9),
        (JobStatus.COMPLETED, -5),
        (JobStatus.IN_PROGRESS, 0),
        (JobStatus.SCHEDULED, 1),
        (JobStatus.SCHEDULED, 3),
        (JobStatus.SCHEDULED, 6),
        (JobStatus.DRAFT, 10),
        (JobStatus.CANCELLED, -3),
        (JobStatus.ON_HOLD, 2),
    ]

    for index, (job_status, day_offset) in enumerate(plan):
        parcel = parcels[index % len(parcels)]
        product = products[index % len(products)]
        drone = drones[index % len(drones)]
        operator = operators[index % len(operators)]
        prescription = prescriptions.get(str(parcel.id))

        sprayable, _ = compliance.sprayable_area_ha(db, parcel)
        scheduled = now + timedelta(days=day_offset, hours=random.randint(-3, 3))
        dose = round(random.uniform(product.min_dose or 1.0, product.max_dose or 3.0), 2)

        organization.job_code_sequence += 1
        job = Job(
            organization_id=organization.id,
            code=compliance.next_reference(
                organization.job_code_prefix, organization.job_code_sequence
            ),
            parcel_id=parcel.id,
            customer_id=parcel.customer_id,
            prescription_map_id=prescription.id if prescription else None,
            product_id=product.id,
            service_type=random.choice(
                [ServiceType.HERBICIDE, ServiceType.FUNGICIDE, ServiceType.INSECTICIDE]
            ),
            status=job_status,
            priority=random.choice(list(JobPriority)),
            dose=dose,
            dose_unit=product.dose_unit,
            target_area_ha=sprayable or parcel.area_ha,
            total_volume_planned_l=round(dose * (sprayable or parcel.area_ha), 2),
            target_pest=product.target_pests[0] if product.target_pests else None,
            scheduled_start=scheduled,
            scheduled_end=scheduled + timedelta(hours=2),
            assigned_operator_id=operator.id,
            drone_id=drone.id,
            parcel_geometry_snapshot=parcel.geometry,
            parcel_name_snapshot=parcel.name,
            created_by_id=admin.id,
        )

        if job_status in (JobStatus.COMPLETED, JobStatus.VERIFIED, JobStatus.IN_PROGRESS):
            job.started_at = scheduled
            job.wind_speed_ms = round(random.uniform(0.8, 3.4), 1)
            job.wind_direction_deg = round(random.uniform(0, 359), 0)
            job.temperature_c = round(random.uniform(12, 28), 1)
            job.humidity_pct = round(random.uniform(35, 78), 0)
            job.weather_source = "open-meteo"

        if job_status in (JobStatus.COMPLETED, JobStatus.VERIFIED):
            job.completed_at = scheduled + timedelta(hours=random.uniform(1.0, 2.5))
            job.actual_area_ha = round(job.target_area_ha * random.uniform(0.96, 1.0), 3)
            job.actual_volume_l = round(job.actual_area_ha * dose, 2)
            job.tank_refills = max(1, int(job.actual_volume_l / (drone.tank_capacity_l or 30)))

        if job_status == JobStatus.VERIFIED:
            job.verified_at = (job.completed_at or utcnow()) + timedelta(hours=6)
            job.verified_by_id = admin.id

        if job_status == JobStatus.CANCELLED:
            job.cancel_reason = CancelReason.WEATHER
            job.cancel_note = "Viento sostenido por encima del límite operativo."

        if job_status == JobStatus.ON_HOLD:
            job.status_before_hold = JobStatus.SCHEDULED
            job.hold_reason = "Pendiente de confirmación del cliente."

        db.add(job)
        db.flush()

        db.add(
            JobEvent(
                job_id=job.id,
                action="created",
                to_status=JobStatus.DRAFT,
                actor_id=admin.id,
                actor_name=admin.full_name,
                created_at=job.created_at or now,
            )
        )
        if job.started_at:
            db.add(
                JobEvent(
                    job_id=job.id,
                    action="started",
                    from_status=JobStatus.SCHEDULED,
                    to_status=JobStatus.IN_PROGRESS,
                    actor_id=operator.id,
                    actor_name=operator.full_name,
                    created_at=job.started_at,
                )
            )
        if job.completed_at:
            db.add(
                JobEvent(
                    job_id=job.id,
                    action="completed",
                    from_status=JobStatus.IN_PROGRESS,
                    to_status=JobStatus.COMPLETED,
                    actor_id=operator.id,
                    actor_name=operator.full_name,
                    created_at=job.completed_at,
                )
            )
            record = compliance.build_record(db, job)
            db.flush()
            # Verified jobs also have a signed register entry.
            if job_status == JobStatus.VERIFIED:
                compliance.sign(record, admin)

    db.flush()


def _create_content(db: Session, organization: Organization) -> None:
    for position, (title, service_type, icon, summary, crops, benefits, price, unit) in enumerate(
        SERVICE_SEEDS
    ):
        slug = slugify(title)
        exists = db.execute(
            select(Service).where(Service.organization_id == organization.id, Service.slug == slug)
        ).scalar_one_or_none()
        if exists:
            continue
        db.add(
            Service(
                organization_id=organization.id,
                slug=slug,
                title=title,
                summary=summary,
                service_type=service_type,
                icon=icon,
                crops=crops,
                benefits=benefits,
                price_from=price,
                price_unit=unit,
                position=position,
                is_featured=position < 3,
                seo_title=f"{title} con drones en Lleida | AgroDron",
                seo_description=summary[:300],
                body_md=(
                    f"## {title}\n\n{summary}\n\n"
                    "### Cómo trabajamos\n\n"
                    "1. **Visita técnica y delimitación de la parcela.** Cargamos su contorno "
                    "desde SIGPAC o lo dibujamos sobre ortofoto.\n"
                    "2. **Prescripción.** Definimos la dosis, uniforme o variable por zonas, "
                    "y las bandas de seguridad obligatorias.\n"
                    "3. **Aplicación.** Un operador con licencia ROPO ejecuta el vuelo y registra "
                    "las condiciones meteorológicas en el momento del tratamiento.\n"
                    "4. **Registro.** Recibe el certificado del tratamiento y su cuaderno de campo "
                    "actualizado automáticamente.\n"
                ),
            )
        )

    for position, (title, media_type, service_type, crop, province) in enumerate(GALLERY_SEEDS):
        gallery_exists = db.execute(
            select(GalleryItem).where(
                GalleryItem.organization_id == organization.id, GalleryItem.title == title
            )
        ).scalar_one_or_none()
        if gallery_exists:
            continue
        db.add(
            GalleryItem(
                organization_id=organization.id,
                title=title,
                description=f"{title}. Campaña {date.today().year} en la provincia de {province}.",
                media_type=media_type,
                # Placeholder assets: replace with the client's own media at launch.
                media_url=(
                    f"https://images.unsplash.com/photo-1500382017468-9049fed747ef"
                    f"?w=1600&q=80&sig={position}"
                    if media_type == MediaType.IMAGE
                    else "https://stream.mux.com/placeholder.m3u8"
                ),
                poster_url=(
                    f"https://images.unsplash.com/photo-1625246333195-78d9c38ad449?w=1200&q=80&sig={position}"
                    if media_type == MediaType.VIDEO
                    else None
                ),
                width=1600,
                height=1067,
                duration_seconds=95 if media_type == MediaType.VIDEO else None,
                service_type=service_type,
                crop=crop,
                municipality="Lleida",
                province=province,
                captured_at=date.today() - timedelta(days=position * 21),
                drone_model=random.choice(["DJI Agras T40", "DJI Agras T30", "XAG P100 Pro"]),
                area_treated_ha=round(random.uniform(4, 45), 1),
                position=position,
                is_featured=position < 4,
            )
        )

    for position, (author, role, quote, rating) in enumerate(TESTIMONIAL_SEEDS):
        testimonial_exists = db.execute(
            select(Testimonial).where(
                Testimonial.organization_id == organization.id,
                Testimonial.author_name == author,
            )
        ).scalar_one_or_none()
        if testimonial_exists:
            continue
        db.add(
            Testimonial(
                organization_id=organization.id,
                author_name=author,
                author_role=role,
                quote=quote,
                rating=rating,
                position=position,
            )
        )


def _create_leads(db: Session, organization: Organization) -> None:
    if db.execute(select(Lead).where(Lead.organization_id == organization.id)).first():
        return

    specs = [
        ("Ramon Vidal", "ramon.vidal@example.com", "Maíz", 34.0, LeadStatus.NEW, "Balaguer"),
        (
            "Cristina Molas",
            "cristina@example.com",
            "Fruta de hueso",
            12.5,
            LeadStatus.CONTACTED,
            "Aitona",
        ),
        ("Sergi Tomàs", "sergi.tomas@example.com", "Alfalfa", 58.0, LeadStatus.QUOTED, "Alfarràs"),
        ("Núria Prats", "nuria.prats@example.com", "Viña", 8.0, LeadStatus.LOST, "Raimat"),
    ]
    for index, (name, email_address, crop, hectares, lead_status, municipality) in enumerate(specs):
        db.add(
            Lead(
                organization_id=organization.id,
                reference_code=compliance.new_lead_reference(),
                name=name,
                email=email_address,
                phone=f"+34 6{random.randint(10000000, 99999999)}",
                preferred_contact=random.choice(list(ContactMethod)),
                municipality=municipality,
                province="Lleida",
                crop_type=crop,
                approx_hectares=hectares,
                service_type=random.choice(list(ServiceType)),
                desired_start=date.today() + timedelta(days=random.randint(7, 40)),
                message="Nos interesa conocer disponibilidad y precio por hectárea.",
                consent_privacy=True,
                consent_marketing=index % 2 == 0,
                consent_at=utcnow(),
                consent_ip="127.0.0.1",
                status=lead_status,
                lost_reason="Precio fuera de presupuesto"
                if lead_status == LeadStatus.LOST
                else None,
            )
        )


def seed() -> None:
    configure_logging()
    with SessionLocal() as db:
        organization = _get_or_create_organization(db)
        users = _create_users(db, organization)
        customers = _create_customers(db, organization)
        products, drones = _create_catalog(db, organization)

        admin = users[UserRole.ORG_ADMIN.value]
        operators = [
            users["operador@agrodron.example"],
            users["operador2@agrodron.example"],
        ]

        parcels = _create_parcels(db, organization, customers, admin)
        prescriptions = _create_prescriptions(db, parcels, admin)
        _create_jobs(db, organization, parcels, prescriptions, products, drones, operators, admin)
        _create_content(db, organization)
        _create_leads(db, organization)

        db.commit()

    logger.info("seed_completed")
    print("\n" + "=" * 70)
    print("  Datos de demostración cargados")
    print("=" * 70)
    print(f"  Administración   admin@agrodron.example        / {DEMO_PASSWORD}")
    print(f"  Operador         operador@agrodron.example     / {DEMO_PASSWORD}")
    print(f"  Cliente          cliente@coopsegria.example    / {DEMO_PASSWORD}")
    print(f"  Solo consulta    consulta@agrodron.example     / {DEMO_PASSWORD}")
    print(
        f"  Plataforma       {settings.FIRST_SUPERADMIN_EMAIL} / {settings.FIRST_SUPERADMIN_PASSWORD}"
    )
    print("=" * 70 + "\n")


if __name__ == "__main__":
    seed()
