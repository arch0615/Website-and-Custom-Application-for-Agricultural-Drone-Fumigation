# Operación

## Despliegue

```bash
cd /opt/agrodron
git pull
./infra/deploy.sh
```

El script, en este orden: comprueba que `.env` no conserva valores de ejemplo,
hace copia de seguridad de la base de datos, construye las imágenes, aplica las
migraciones, levanta los servicios y espera a que API y web respondan. Si algo
falla, se detiene antes de dejar el sistema a medias.

```bash
./infra/deploy.sh --rollback   # vuelve a la etiqueta anterior
```

El *rollback* devuelve las imágenes, **no** la base de datos. Por eso las
migraciones deben ser compatibles hacia atrás: añada columnas, no las elimine en
el mismo despliegue.

---

## Copias de seguridad

### Automática

`deploy.sh` hace una copia antes de cada migración y conserva las 14 últimas en
`.deploy/`.

### Programada

```cron
# Diaria a las 03:00
0 3 * * * cd /opt/agrodron && docker compose exec -T db \
  pg_dump -U agrodron agrodron | gzip > /backups/agrodron-$(date +\%F).sql.gz

# Retención de 30 días
0 4 * * * find /backups -name 'agrodron-*.sql.gz' -mtime +30 -delete
```

Copie también el bucket de almacenamiento: la base de datos guarda las *claves*
de los archivos, no su contenido.

### Restauración — pruébela antes de necesitarla

```bash
docker compose stop api worker web

gunzip -c /backups/agrodron-2026-08-01.sql.gz | \
  docker compose exec -T db psql -U agrodron -d agrodron

docker compose start api worker web
docker compose exec api alembic current   # confirme la revisión
```

> Una copia de seguridad no verificada no es una copia de seguridad. Restaure en
> un entorno de pruebas al menos una vez por trimestre.

---

## Supervisión

### Comprobaciones de estado

| Ruta | Significado |
|---|---|
| `GET /health` | El proceso responde |
| `GET /health/ready` | Base de datos accesible; estado de Redis |

`ready` devuelve `degraded` si Redis no responde: la aplicación sigue
funcionando, con la limitación de peticiones en memoria.

### Registros

JSON estructurado en producción, con `request_id` para correlacionar. Las
peticiones que superan un segundo se registran como `slow_request`.

```bash
docker compose logs -f api
docker compose logs -f api | grep '"level":"ERROR"'
docker compose logs -f api | grep slow_request
```

### Qué vigilar

| Señal | Umbral sugerido |
|---|---|
| Tasa de error 5xx | > 1% durante 5 min |
| Latencia p95 | > 1 s durante 10 min |
| Conexiones de base de datos | > 80% del máximo |
| Profundidad de la cola Celery | > 100 tareas |
| Espacio en disco | < 20% libre |
| Caducidad del certificado | < 14 días |

---

## Tareas programadas

Las ejecuta Celery Beat (servicio `beat` en el *compose* de producción):

| Tarea | Frecuencia | Función |
|---|---|---|
| `send_daily_digests` | 06:00 | Agenda del día a cada operador |
| `check_compliance_alerts` | 07:00 | Licencias por caducar y mantenimientos vencidos |
| `flag_overdue_jobs` | cada 30 min | Avisa de trabajos que superan su hora prevista |
| `purge_expired_tokens` | 03:30 | Limpieza de tokens caducados |

```bash
docker compose exec worker celery -A app.workers.celery_app.celery_app inspect active
docker compose exec worker celery -A app.workers.celery_app.celery_app call \
  app.workers.celery_app.check_compliance_alerts
```

---

## Escalado

**Primero mida.** Con 50 organizaciones, 5.000 parcelas y 20.000 trabajos, una
sola máquina de 4 vCPU y 8 GB es suficiente.

Cuando haga falta, en este orden:

1. **Más *workers* de uvicorn** — `--workers` = 2 × núcleos.
2. **Réplica de lectura** para los agregados del panel.
3. **CDN** delante de las rutas de marketing (ya son estáticas).
4. **Teselas vectoriales** para el visor de mapa si una organización supera las
   ~2.000 parcelas. El endpoint `/parcels/map` ya admite simplificación.
5. **Separar Celery** a su propia máquina cuando el procesado de archivos compita
   con las peticiones.

### Consultas más pesadas
- Listado de trabajos con filtros — mitigado por `ix_jobs_open`.
- `/parcels/map` sin *bounding box* — use siempre `bbox` en el visor.
- Panel de métricas — candidato natural a vista materializada.

---

## Incidencias frecuentes

### La API no arranca
```bash
docker compose logs api | tail -50
docker compose exec db pg_isready -U agrodron
docker compose exec api alembic current   # ¿migraciones pendientes?
```

### Los usuarios pierden la sesión constantemente
Casi siempre es configuración de cookies: `COOKIE_SECURE=true` sin HTTPS, o
dominios distintos entre web y API. En producción ambos deben servirse desde el
mismo dominio a través del proxy.

### Las subidas fallan
```bash
docker compose logs api | grep -i storage
docker compose exec api python -c \
  "from app.services.storage import get_storage; print(get_storage())"
```
Si informa `LocalStorage` en producción, las credenciales de S3 no están llegando.

### El procesado de prescripciones no avanza
```bash
docker compose ps worker
docker compose exec redis redis-cli ping
docker compose logs worker | tail -50
```

### La base de datos va lenta
```bash
docker compose exec db psql -U agrodron -d agrodron -c \
  "SELECT query, calls, mean_exec_time FROM pg_stat_statements
   ORDER BY mean_exec_time DESC LIMIT 10;"

docker compose exec db psql -U agrodron -d agrodron -c \
  "SELECT schemaname, relname, n_dead_tup FROM pg_stat_user_tables
   ORDER BY n_dead_tup DESC LIMIT 10;"
docker compose exec db vacuumdb -U agrodron -d agrodron --analyze
```

---

## Actuación ante una incidencia de seguridad

1. **Contener.** Revoque las sesiones afectadas:
   ```sql
   UPDATE refresh_tokens SET revoked_at = now() WHERE revoked_at IS NULL;
   ```
2. **Evaluar.** Consulte `audit_logs` filtrando por usuario y franja horaria.
3. **Rotar.** Cambie `SECRET_KEY` (invalida todos los JWT), las credenciales de
   base de datos y las de almacenamiento.
4. **Comunicar.** Si hay datos personales implicados, valore la obligación de
   notificar a la autoridad de control en 72 horas.
5. **Registrar.** Anote qué ocurrió y qué se cambió para evitar la repetición.

---

## Mantenimiento periódico

| Periodicidad | Tarea |
|---|---|
| Semanal | Revisar errores y registros de tratamiento pendientes de firma |
| Mensual | Actualizar dependencias; revisar avisos de `pip-audit` y `npm audit` |
| Trimestral | **Restaurar una copia en un entorno de pruebas**; revisar permisos de usuario |
| Anual | Revisar la política de retención; renovar seguros y certificaciones |
