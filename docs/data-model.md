# Modelo de datos

## Diagrama de relaciones

```
Organization ─┬─< User ──< OperatorProfile
              │      └──< RefreshToken, PasswordResetToken, Notification, SavedView
              ├─< Invitation
              ├─< Customer ──< (User con rol CLIENT)
              ├─< Lead ──< LeadNote
              ├─< Parcel ─┬─< ParcelZone
              │           ├─< ParcelAttachment
              │           ├─< ParcelGeometryHistory
              │           └─< PrescriptionMap ──< PrescriptionZone
              ├─< Product
              ├─< Drone ──< MaintenanceWindow
              ├─< Job ────┬─< JobEvent          (sólo adición)
              │           ├─< JobAttachment
              │           └─< Flight ──< TrackPoint   (reservadas, vacías)
              ├─< TreatmentRecord  (1:1 con Job, sin borrado)
              ├─< Incident
              ├─< Service, GalleryItem, Testimonial   (contenido del sitio)
              └─< AuditLog        (sólo adición)
```

## Convenciones

| Convención | Aplicación |
|---|---|
| Clave primaria | UUID v4 generado en la aplicación |
| Marcas de tiempo | `created_at` / `updated_at` con zona horaria, gestionadas por el servidor |
| Borrado | Lógico (`deleted_at`) en las entidades de negocio |
| Alcance | Toda tabla de negocio lleva `organization_id` indexado |
| Enumeraciones | Cadenas nativas, no tipos ENUM: una migración menos por cada valor nuevo |
| Geometría | `geometry(POLYGON, 4326)` con índice GiST |

---

## Entidades principales

### Organization
El *tenant*: una empresa de fumigación. Guarda además sus parámetros operativos:
límite de viento, banda de seguridad por defecto, prefijo y contador de códigos
de trabajo.

### Customer
El agricultor o la sociedad titular. **Es la unidad de aislamiento para los
usuarios con rol `CLIENT`**: cada uno queda fijado a un `customer_id` y todas sus
consultas se filtran por él, de modo que un agricultor nunca ve las parcelas de
otro aunque compartan empresa de servicios.

> Refinamiento respecto al planteamiento inicial: el plan hablaba de convertir
> una solicitud en «organización + usuario cliente». En la práctica la
> organización es la empresa de drones, y el agricultor es un `Customer` dentro
> de ella. Es más simple y refleja la realidad; el aislamiento es igual de
> estricto.

### Parcel
El cimiento geoespacial.

| Campo | Nota |
|---|---|
| `geometry` | Polígono en WGS84, validado y reparado en la entrada |
| `centroid` | Derivado; permite el visor de mapa sin leer el polígono completo |
| `area_ha` | Calculado sobre proyección de área equivalente, no en grados |
| `geometry_version` | Se incrementa en cada modificación del contorno |
| `cadastral_ref` | Referencia SIGPAC o catastral, con índice trigrama para búsqueda |

**`ParcelGeometryHistory`** conserva el contorno anterior en cada modificación.
Sin esto, corregir una linde alteraría retroactivamente la superficie declarada
en tratamientos ya ejecutados.

**`ParcelZone`** son subpolígonos: bandas de seguridad (`BUFFER`), zonas de
exclusión (`EXCLUSION`) y zonas agronómicas (`MANAGEMENT`). Las dos primeras se
restan del polígono para obtener la superficie tratable, que es la que se
propone al crear un trabajo y la que acaba en el registro.

### PrescriptionMap y PrescriptionZone
Prescripción versionada por parcela. Subir un archivo nuevo crea la versión N+1;
las anteriores se conservan porque hay trabajos que las referencian.

Estadísticas derivadas: `min_rate`, `max_rate`, `avg_rate` (**ponderada por
superficie**, no media aritmética), `total_volume`, `zone_count`,
`covered_area_ha` y `coverage_pct`.

### Job
El núcleo operativo. Referencia parcela, prescripción, producto, operador y dron,
pero guarda además **copias congeladas**: `parcel_geometry_snapshot` y
`parcel_name_snapshot`. Un trabajo debe seguir describiendo lo que se trató,
aunque después se renombre la parcela o se corrija su contorno.

Máquina de estados, aplicada en el servidor:

```
DRAFT ──► SCHEDULED ──► IN_PROGRESS ──► COMPLETED ──► VERIFIED
  │           │  ▲            │              (fin del recorrido)
  │           ▼  │            │
  │        ON_HOLD ───────────┤
  ▼           ▼               ▼
CANCELLED ◄───────────────────┘
```

Además, hay campos que dejan de ser editables según el estado
(`services/jobstate.py`), y `VERIFIED` bloquea el registro por completo.

### JobEvent
Registro de sólo adición del ciclo de vida: quién, cuándo, de qué estado a cuál y
por qué. Nunca se actualiza ni se borra. Es la columna vertebral de la
trazabilidad.

### TreatmentRecord
El asiento legal. Todos sus campos relevantes están **desnormalizados a
propósito**: el registro debe sobrevivir a la modificación o el borrado de las
entidades de las que procede.

Particularidades frente al resto del modelo:

- No hay borrado ni creación manual.
- Índice único **parcial**: un único asiento *vigente* por trabajo
  (`WHERE superseded_at IS NULL`). Sin el «parcial», una rectificación sería
  imposible, porque comparte `job_id` con el original.
- `record_hash`: SHA-256 sobre la serialización canónica.
- `amended_from_id` y `superseded_at` encadenan las rectificaciones.

### Flight y TrackPoint
**Creadas vacías.** Existen para que añadir el monitoreo en tiempo real sea un
cambio de código y no una migración sobre datos de producción. Coste actual: dos
tablas sin filas.

---

## Índices

### Espaciales (GiST)
`parcels.geometry`, `parcels.centroid`, `parcel_zones.geometry`,
`prescription_zones.geometry`, `track_points.geom`.

### Trigrama (GIN, `pg_trgm`)
Aceleran las búsquedas `ILIKE '%término%'` de las pantallas de listado:
`parcels.name`, `parcels.cadastral_ref`, `customers.name`, `jobs.code`,
`products.commercial_name`.

### Parciales
```sql
-- La lectura más frecuente de toda la aplicación
CREATE INDEX ix_jobs_open ON jobs (organization_id, scheduled_start)
  WHERE deleted_at IS NULL
    AND status IN ('DRAFT','SCHEDULED','IN_PROGRESS','ON_HOLD');

-- Alimenta la alerta de registros pendientes de firma
CREATE INDEX ix_treatment_records_unsigned
  ON treatment_records (organization_id, start_at)
  WHERE signed_at IS NULL AND superseded_at IS NULL;
```

### Compuestos
`(organization_id, status)` en trabajos y solicitudes;
`(organization_id, customer_id)` en parcelas y trabajos;
`(assigned_operator_id, scheduled_start)` para la agenda del operador.

---

## Reglas de integridad referencial

| Relación | Comportamiento | Motivo |
|---|---|---|
| `jobs.parcel_id` | `RESTRICT` | No se puede borrar una parcela con trabajos |
| `jobs.product_id` | `RESTRICT` | Igual para productos |
| `treatment_records.job_id` | `RESTRICT` | El asiento ancla el trabajo |
| `users.customer_id` | `SET NULL` | Al eliminar un titular, su usuario se desvincula y se suspende |
| `job_events.job_id` | `CASCADE` | El histórico acompaña al trabajo |
| `parcel_zones.parcel_id` | `CASCADE` | Las zonas no tienen sentido sin la parcela |

---

## Migraciones

Una única migración inicial (`0001_initial_schema.py`) que habilita PostGIS,
`uuid-ossp` y `pg_trgm`, crea el esquema desde los metadatos de SQLAlchemy y
añade los índices espaciales, trigrama y parciales.

Para cambios posteriores:

```bash
make migration m="descripción del cambio"
# revise siempre el archivo generado antes de aplicarlo
make migrate
```

En producción, aplique el patrón *expand-then-contract*: primero añadir, después
migrar los datos, y sólo en un despliegue posterior eliminar. Así conviven la
versión antigua y la nueva durante el relevo.
