# Arquitectura

## Vista general

```
                          ┌──────────────────────────┐
   Agricultores  ────────►│  Sitio público (SSG/ISR) │
   (anónimos)             │  /, /servicios, /galeria │
                          │  /contacto               │
                          └────────────┬─────────────┘
                                       │
   Equipo interno ───────►┌────────────▼─────────────┐
   Clientes              │  Aplicación privada       │
   (autenticados)        │  /app/* (cliente)         │
                          └────────────┬─────────────┘
                                       │  cookies httpOnly + CSRF
                          ┌────────────▼─────────────┐
                          │  FastAPI                 │
                          │  · autenticación y RBAC  │
                          │  · aislamiento multi-tenant
                          │  · reglas de cumplimiento│
                          └───┬──────────┬───────┬───┘
                              │          │       │
              ┌───────────────▼──┐  ┌────▼────┐ ┌▼──────────────┐
              │ PostgreSQL       │  │ Redis   │ │ S3 / MinIO    │
              │ + PostGIS        │  │ + Celery│ │ (prefirmado)  │
              └──────────────────┘  └─────────┘ └───────────────┘
```

## Por qué está partido así

El encargo contiene dos productos con objetivos opuestos:

| | Sitio público | Aplicación |
|---|---|---|
| Audiencia | Anónima, llega por buscador | Autenticada, sesión larga |
| Objetivo | Velocidad de carga y SEO | Corrección e integridad del dato |
| Lectura/escritura | Casi sólo lectura | Escritura intensiva |

Un único SPA habría perjudicado el SEO y el LCP de las páginas públicas, que son
un requisito explícito. Next.js resuelve ambos en un mismo código base:

- Las rutas de marketing se **prerenderizan** con revalidación incremental (ISR)
  y envían prácticamente cero JavaScript.
- Las rutas bajo `/app` son componentes de cliente que hablan con la API.

## Decisiones registradas

### ADR-1 · FastAPI en lugar de Node para la API

**Contexto.** El dominio es geoespacial: validar polígonos, calcular superficies
sobre proyecciones de área equivalente, recortar zonas de prescripción contra el
contorno de la parcela y, en la hoja de ruta, planificar rutas de vuelo.

**Decisión.** Python con Shapely, pyproj y, opcionalmente, GeoPandas y rasterio.

**Consecuencia.** El repositorio tiene dos lenguajes. A cambio, las operaciones
geométricas son directas en lugar de reimplementarse a mano. Si el equipo fuese
exclusivamente JavaScript, Node con Fastify sería defendible, pero acabaría
necesitando un servicio Python para la parte raster de todos modos.

### ADR-2 · PostGIS, no coordenadas en columnas sueltas

**Contexto.** El encargo describe «creación de parcelas» sin mencionar geometría.

**Decisión.** `geometry(POLYGON, 4326)` con índices GiST.

**Consecuencia.** Permite consultas por *bounding box* para el visor de mapa,
detección de solapes al importar, y el cálculo de la superficie tratable
descontando bandas de seguridad. Un esquema puramente relacional habría obligado
a rehacerlo al llegar los mapas de prescripción.

### ADR-3 · Superficie en hectáreas reales

**Contexto.** El área de un polígono en grados no es una superficie.

**Decisión.** Se proyecta cada geometría a una Lambert Azimutal de Área
Equivalente centrada en su propio centroide antes de medir
([`services/geo.py`](../apps/api/app/services/geo.py)).

**Consecuencia.** Precisión suficiente para una parcela en cualquier latitud. Si
pyproj no estuviera disponible, hay un cálculo esférico de reserva para que la
API siga funcionando degradada en lugar de fallar.

### ADR-4 · Tablas de telemetría creadas vacías

**Contexto.** El monitoreo en tiempo real está fuera del MVP pero en la hoja de
ruta, y el encargo exige que la arquitectura no lo bloquee.

**Decisión.** `flights` y `track_points` existen desde la primera migración con
sus índices, y no se escriben.

**Consecuencia.** Añadir telemetría es un cambio de código, no una migración
sobre datos operativos en producción. Coste hoy: dos tablas vacías.

### ADR-5 · El aislamiento multi-tenant vive en el repositorio

**Contexto.** Un agricultor no debe ver las parcelas de otro, ni una empresa las
de otra.

**Decisión.** `scope_to_tenant()` en [`api/deps.py`](../apps/api/app/api/deps.py)
se aplica a **toda** consulta. Los recursos ajenos devuelven `404`, no `403`.

**Consecuencia.** La interfaz nunca decide qué se ve. Hay pruebas parametrizadas
que recorren cada recurso comprobando que otra organización no puede leerlo,
modificarlo ni eliminarlo.

### ADR-6 · El registro de tratamientos no se puede borrar

**Contexto.** El registro de aplicaciones fitosanitarias es una obligación legal.

**Decisión.** No existe endpoint de borrado ni de creación manual. Los asientos
se generan al completar el trabajo; las correcciones crean un asiento nuevo que
sustituye al anterior conservando ambos, y cada uno lleva un SHA-256 sobre sus
campos legalmente relevantes.

**Consecuencia.** El CRUD es deliberadamente asimétrico respecto al resto del
sistema. Ver [`compliance.md`](compliance.md).

### ADR-7 · Vídeo servido por un proveedor externo

**Contexto.** La galería incluye vídeo y la velocidad de carga es innegociable.

**Decisión.** El modelo guarda una URL de proveedor y una imagen *poster*; el
reproductor sólo se monta cuando el usuario lo pide.

**Consecuencia.** Requiere una suscripción de streaming (Mux, Cloudinary,
Bunny). Alojar MP4 propio habría hecho imposible cumplir el presupuesto de carga.

### ADR-8 · Sesión en cookies httpOnly con refresh rotatorio

**Contexto.** La aplicación se usa desde el móvil en campo; una sesión que expira
a media faena es inaceptable, y `localStorage` es vulnerable a XSS.

**Decisión.** Access token de 15 minutos y refresh rotatorio de 14 días, ambos en
cookies `httpOnly`. El cliente reintenta una vez de forma transparente ante un
401. La reutilización de un refresh ya rotado revoca toda la familia de tokens.

**Consecuencia.** El robo de una cookie se detecta y corta la sesión. Como
contrapartida, la protección CSRF es obligatoria: token de doble envío en cookie
legible más cabecera.

## Flujo de una aplicación completa

```
1. Parcela        dibujada o importada → validada → superficie calculada
                  → bandas de seguridad descontadas
2. Prescripción   archivo subido → analizado → zonas recortadas a la parcela
                  → estadísticas ponderadas por superficie
3. Trabajo        parcela + prescripción + producto + operador + dron
                  → validaciones de agenda → programado
4. Pre-vuelo      licencia, autorización del producto para el cultivo, dosis,
                  seguro del dron, viento → bloqueo o aviso
5. Ejecución      lista de comprobación + meteorología capturada
                  → estado IN_PROGRESS, evento inmutable
6. Finalización   superficie y volumen reales → desviación justificada si >10%
                  → registro de tratamiento generado automáticamente
7. Verificación   firma del responsable → el trabajo queda inmutable
8. Registro       firma → hash SHA-256 → certificado y cuaderno de campo
```

## Puntos de extensión previstos

| Funcionalidad futura | Dónde encaja |
|---|---|
| Planificación automática de rutas | Nuevo servicio que consume `PrescriptionZone` y escribe el orden de `Job.sequence_order` |
| Monitoreo en tiempo real | `Flight` y `TrackPoint`, ya creadas; añadir WebSocket junto al *status board* que hoy hace *polling* |
| Analítica avanzada | Vistas materializadas sobre `TreatmentRecord`; los agregados del panel ya están aislados en `api/v1/metrics.py` |
| App móvil nativa | La API ya acepta `Authorization: Bearer`, sin depender de cookies |
| Multi-idioma | El enrutado i18n está preparado en Next.js; falta extraer las cadenas |
