# AgroDron — sitio web y aplicación de gestión para fumigación agrícola con drones

Monorepo con dos productos que comparten una única API:

1. **Sitio web público** — páginas de servicios, galería de fotos y vídeos y
   formulario de solicitud de presupuesto en cuatro pasos.
2. **Aplicación de gestión** — parcelas georreferenciadas, mapas de prescripción
   de dosis variable, ciclo completo de trabajos de fumigación y **registro de
   tratamientos fitosanitarios** con firma y código de integridad.

---

## Índice

- [Stack](#stack)
- [Puesta en marcha](#puesta-en-marcha)
- [Estructura del repositorio](#estructura-del-repositorio)
- [Variables de entorno](#variables-de-entorno)
- [Comandos disponibles](#comandos-disponibles)
- [Usuarios de demostración](#usuarios-de-demostración)
- [Modelo de roles](#modelo-de-roles)
- [Despliegue](#despliegue)
- [Documentación adicional](#documentación-adicional)
- [Resolución de problemas](#resolución-de-problemas)

---

## Stack

| Capa | Tecnología | Motivo |
|---|---|---|
| Front-end | Next.js 15 (App Router) + React 18 + TypeScript | Páginas públicas prerenderizadas para SEO y velocidad; app privada renderizada en cliente |
| Estilos | Tailwind CSS con tokens propios | Un único fichero (`tailwind.config.ts`) define toda la identidad visual |
| Mapas | MapLibre GL + editor de polígonos propio | Sin dependencias de plugins; edición usable con una mano en campo |
| API | FastAPI (Python 3.12) + SQLAlchemy 2 | El dominio es geoespacial: Shapely, pyproj y GeoPandas no tienen equivalente en Node |
| Base de datos | PostgreSQL 16 + PostGIS 3.4 | Una parcela es un polígono, no un campo de texto |
| Tareas asíncronas | Celery + Redis | Procesar un shapefile de 50 MB no puede bloquear una petición |
| Almacenamiento | S3 / MinIO con URLs prefirmadas | Los archivos nunca atraviesan la API |
| Autenticación | Argon2id + JWT corto + refresh rotatorio en cookie httpOnly | Sesión invisible para el usuario, robo de cookie detectable |

---

## Puesta en marcha

### Con Docker (recomendado)

```bash
git clone <url-del-repositorio-privado> agrodron
cd agrodron

cp .env.example .env
# Genere una clave real:
python3 -c "import secrets; print(secrets.token_urlsafe(64))"
# …y péguela en SECRET_KEY dentro de .env

make up        # levanta db, redis, minio, api, worker y web
make migrate   # crea el esquema
make seed      # carga datos de demostración
```

| Servicio | URL |
|---|---|
| Sitio web y aplicación | http://localhost:3000 |
| API (documentación interactiva) | http://localhost:8000/docs |
| Bandeja de correo de pruebas | http://localhost:8025 |
| Consola de almacenamiento (MinIO) | http://localhost:9001 |

### Sin Docker

Requisitos: Python 3.11+, Node 20+, PostgreSQL 16 con PostGIS y `pg_trgm`.

```bash
# Base de datos
sudo -u postgres createuser -P agrodron          # contraseña: agrodron
sudo -u postgres createdb -O agrodron agrodron
sudo -u postgres psql -d agrodron -c \
  'CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS pg_trgm;'

# API
cd apps/api
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/alembic upgrade head
.venv/bin/python -m app.seed
.venv/bin/uvicorn app.main:app --reload --port 8000

# Front-end (en otra terminal)
cd apps/web
npm install
npm run dev
```

> Redis y MinIO son opcionales en desarrollo. Sin Redis, la limitación de
> peticiones usa un contador en memoria; sin MinIO, los archivos se guardan en
> `apps/api/storage/`. La aplicación funciona igualmente.

### Extras opcionales del backend

La lectura de shapefiles y de GeoTIFF requiere dependencias adicionales pesadas
que no se instalan por defecto:

```bash
cd apps/api
.venv/bin/pip install geopandas   # shapefiles comprimidos (.zip)
.venv/bin/pip install rasterio    # GeoTIFF (mapas de vigor continuos)
```

Sin ellas, la API devuelve un mensaje explicando qué falta en lugar de un error
opaco, y los formatos GeoJSON, KML y KMZ siguen funcionando.

---

## Estructura del repositorio

```
.
├── apps/
│   ├── api/                    FastAPI
│   │   ├── alembic/            Migraciones
│   │   ├── app/
│   │   │   ├── api/v1/         Routers (uno por contexto)
│   │   │   ├── core/           Configuración, BD, seguridad, permisos, errores
│   │   │   ├── models/         Modelos SQLAlchemy
│   │   │   ├── schemas/        Esquemas Pydantic
│   │   │   ├── services/       Lógica de dominio (geo, cumplimiento, informes…)
│   │   │   ├── workers/        Tareas Celery
│   │   │   ├── main.py         Fábrica de la aplicación
│   │   │   └── seed.py         Datos de demostración
│   │   └── tests/              100 pruebas
│   └── web/                    Next.js
│       ├── app/
│       │   ├── (marketing)/    Sitio público
│       │   ├── (auth)/         Acceso, invitaciones, contraseña
│       │   └── app/            Aplicación privada
│       ├── components/         Biblioteca de interfaz, mapa, ejecución en campo
│       └── lib/                Cliente de API, tipos, formateo
├── docs/                       Arquitectura, seguridad, cumplimiento, operación
├── infra/                      Compose de producción, proxy, despliegue
├── docker-compose.yml
├── Makefile
└── WORK_SCHEDULE.txt           Plan de trabajo de 18 semanas
```

---

## Variables de entorno

Todas están documentadas en [`.env.example`](.env.example). Las que **debe**
cambiar antes de exponer el sistema:

| Variable | Descripción |
|---|---|
| `SECRET_KEY` | Firma los JWT y los tokens opacos. 64 caracteres aleatorios. |
| `POSTGRES_PASSWORD` | Contraseña de la base de datos. |
| `COOKIE_SECURE` | `true` en producción: las cookies de sesión sólo viajarán por HTTPS. |
| `BACKEND_CORS_ORIGINS` | Dominios autorizados. Nunca `*`. |
| `FIRST_SUPERADMIN_PASSWORD` | Contraseña inicial de la cuenta de plataforma. |
| `SMTP_*` | Relé de correo real (las invitaciones y avisos dependen de él). |
| `S3_*` | Almacenamiento de objetos para adjuntos y archivos de prescripción. |

---

## Comandos disponibles

```bash
make help          # lista todos los objetivos

make up            # levanta la pila completa
make down          # la detiene
make logs          # sigue los registros
make migrate       # aplica migraciones
make migration m="descripción"   # crea una migración nueva
make seed          # carga datos de demostración (idempotente)
make psql          # abre una consola de base de datos

make test          # pruebas del backend
make test-cov      # pruebas con informe de cobertura
make lint          # linting de todo el repositorio
make typecheck     # comprobación de tipos
make check         # lint + typecheck + test
make openapi       # exporta docs/openapi.json
```

---

## Usuarios de demostración

Disponibles tras `make seed`. Contraseña: `Demo1234!`

| Correo | Rol | Qué puede hacer |
|---|---|---|
| `admin@agrodron.example` | Administrador | Todo dentro de su organización |
| `operador@agrodron.example` | Operador | Ejecutar trabajos en campo, gestionar parcelas |
| `operador2@agrodron.example` | Operador | Igual (con la licencia próxima a caducar, para ver la alerta) |
| `cliente@coopsegria.example` | Cliente | Sólo sus propias parcelas, trabajos y registros |
| `consulta@agrodron.example` | Consulta | Sólo lectura |

La cuenta de plataforma (`plataforma@agrodron.example`) usa la contraseña de
`FIRST_SUPERADMIN_PASSWORD`.

---

## Modelo de roles

| | Superadmin | Administrador | Operador | Cliente | Consulta |
|---|:--:|:--:|:--:|:--:|:--:|
| Gestionar organizaciones | ✅ | — | — | — | — |
| Invitar y gestionar usuarios | ✅ | ✅ | — | — | — |
| Crear y editar parcelas | ✅ | ✅ | ✅ | — | — |
| Subir mapas de prescripción | ✅ | ✅ | — | — | — |
| Crear y programar trabajos | ✅ | ✅ | ✅ | — | — |
| Ejecutar trabajos en campo | ✅ | ✅ | ✅ | — | — |
| Verificar trabajos | ✅ | ✅ | — | — | — |
| Firmar el registro de tratamientos | ✅ | ✅ | — | — | — |
| Solicitar un tratamiento | — | — | — | ✅ | — |
| Consultar sus propios datos | ✅ | ✅ | ✅ | ✅ | ✅ |

El aislamiento entre organizaciones y entre clientes se aplica en la capa de
repositorio, nunca en la interfaz. Hay pruebas automatizadas que verifican, para
cada recurso, que una organización no puede leer, modificar ni eliminar los datos
de otra, y que reciben `404` (no `403`) para no revelar siquiera su existencia.

---

## Despliegue

```bash
# En el servidor
cp .env.example .env      # rellene los valores reales
chmod +x infra/deploy.sh
./infra/deploy.sh         # copia de seguridad, build, migración, arranque, verificación
./infra/deploy.sh --rollback   # vuelve a la versión anterior
```

El proxy ([`infra/Caddyfile`](infra/Caddyfile)) obtiene y renueva los certificados
TLS automáticamente y sirve la API bajo `/api`, de modo que el navegador ve un
único origen y las cookies de sesión funcionan sin relajar ninguna política.

Detalles completos en [`docs/operations.md`](docs/operations.md).

---

## Documentación adicional

| Documento | Contenido |
|---|---|
| [`docs/architecture.md`](docs/architecture.md) | Diagrama del sistema y decisiones de diseño |
| [`docs/data-model.md`](docs/data-model.md) | Entidades, relaciones y por qué existe cada tabla |
| [`docs/security.md`](docs/security.md) | Autenticación, matriz de permisos y controles |
| [`docs/compliance.md`](docs/compliance.md) | Qué cubre y qué no cubre el registro de tratamientos |
| [`docs/operations.md`](docs/operations.md) | Copias de seguridad, restauración, escalado, incidencias |
| [`docs/admin-guide.md`](docs/admin-guide.md) | Guía para el administrador (no técnica) |
| [`docs/video-script.md`](docs/video-script.md) | Guion del vídeo explicativo |
| [`WORK_SCHEDULE.txt`](WORK_SCHEDULE.txt) | Plan de trabajo de 18 semanas |

---

## Resolución de problemas

**`could not connect to server` al migrar**
PostgreSQL no está en marcha o `POSTGRES_SERVER` apunta a un host equivocado. Con
Docker debe valer `db`; en local, `localhost`.

**`type "geometry" does not exist`**
Falta la extensión PostGIS en la base de datos:
`psql -d agrodron -c 'CREATE EXTENSION postgis;'`

**Las cookies de sesión no se guardan**
En desarrollo, API y web deben compartir dominio (`localhost` en puertos
distintos vale). En producción, ambos deben servirse desde el mismo dominio a
través del proxy y `COOKIE_SECURE` debe ser `true` con HTTPS activo.

**«La lectura de shapefiles requiere geopandas»**
Instale el extra opcional o convierta el archivo a GeoJSON o KML. Ver
[Extras opcionales](#extras-opcionales-del-backend).

**Un trabajo no se deja iniciar**
Es intencionado. Abra el trabajo: el panel muestra el bloqueo concreto (licencia
caducada, producto no autorizado para el cultivo, dosis fuera de rango, seguro
del dron vencido o viento por encima del límite). Ver
[`docs/compliance.md`](docs/compliance.md).

---

## Licencia

Software propietario desarrollado para el cliente. Todos los derechos reservados.
