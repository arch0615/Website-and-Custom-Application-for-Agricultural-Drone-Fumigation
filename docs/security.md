# Seguridad

## Autenticación

### Contraseñas
- **Argon2id**, `time_cost=3`, `memory_cost=64 MiB`, `parallelism=2`.
- Rehash transparente en el siguiente acceso si se endurecen los parámetros.
- Requisitos mínimos: 10 caracteres, mayúscula, minúscula y número. Se validan en
  el servidor; el cliente sólo los refleja.

### Sesión
| Elemento | Duración | Almacenamiento |
|---|---|---|
| Access token (JWT) | 15 min | Cookie `httpOnly`, `Secure`, `SameSite` |
| Refresh token (opaco) | 14 días | Cookie `httpOnly`, sólo se guarda su hash |
| Token CSRF | 14 días | Cookie legible por JavaScript (intencionado) |

El refresh **rota** en cada uso. Si llega uno ya rotado, se revoca la familia
entera y se obliga a iniciar sesión de nuevo: es la señal de que una cookie ha
sido copiada. Cubierto por la prueba
`test_refresh_token_reuse_kills_the_session_family`.

### Protección de fuerza bruta
- Límite por IP y por correo (5/min por defecto).
- Bloqueo temporal de la cuenta tras 8 intentos fallidos (15 min).
- Mensaje de error idéntico exista o no la cuenta, verificado por la prueba
  `test_unknown_account_gives_the_same_message_as_a_wrong_password`.

### Recuperación de contraseña
- Token opaco de un solo uso, 60 minutos, del que sólo se guarda el hash.
- Respuesta idéntica exista o no la cuenta.
- Al restablecer, se revocan todas las sesiones abiertas.

---

## Autorización

### Matriz de permisos

Declarada una sola vez en [`core/permissions.py`](../apps/api/app/core/permissions.py)
y aplicada en la capa de servicio. La interfaz nunca decide.

| Permiso | Superadmin | Admin | Operador | Cliente | Consulta |
|---|:--:|:--:|:--:|:--:|:--:|
| `org:create` / `org:delete` | ✅ | — | — | — | — |
| `org:read` / `org:update` | ✅ | ✅ | R | — | R |
| `user:*` | ✅ | ✅ | R | — | R |
| `customer:*` | ✅ | ✅ | R | — | R |
| `lead:*` | ✅ | ✅ | — | — | R |
| `parcel:read` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `parcel:write` / `parcel:import` | ✅ | ✅ | ✅ | — | — |
| `parcel:delete` | ✅ | ✅ | — | — | — |
| `prescription:read` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `prescription:write` | ✅ | ✅ | — | — | — |
| `catalog:read` | ✅ | ✅ | ✅ | — | ✅ |
| `catalog:write` / `catalog:delete` | ✅ | ✅ | — | — | — |
| `job:read` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `job:write` | ✅ | ✅ | ✅ | — | — |
| `job:execute` | ✅ | ✅ | ✅ | — | — |
| `job:verify` | ✅ | ✅ | — | — | — |
| `job:request` | — | — | — | ✅ | — |
| `job:delete` | ✅ | ✅ | — | — | — |
| `record:read` / `record:export` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `record:sign` / `record:amend` | ✅ | ✅ | — | — | — |
| `audit:read` | ✅ | ✅ | — | — | — |

`R` = sólo lectura.

### Aislamiento multi-tenant

`scope_to_tenant()` en [`api/deps.py`](../apps/api/app/api/deps.py) añade a toda
consulta:

1. `organization_id = <organización del usuario>` salvo para el superadministrador.
2. Para usuarios con rol `CLIENT`, además `customer_id = <su titular>`.

Un recurso de otra organización devuelve **404**, no 403: el API no confirma
siquiera que exista. Las pruebas de `tests/test_tenancy.py` recorren cada recurso
verificando lectura, modificación y borrado cruzados.

---

## Protecciones a nivel de petición

### CSRF
Doble envío: el valor de la cookie `ad_csrf` (legible) debe coincidir con la
cabecera `X-CSRF-Token` en todo `POST`, `PUT`, `PATCH` y `DELETE` autenticado por
cookie. Las peticiones con `Authorization: Bearer` quedan exentas, porque no
sufren CSRF. Cubierto por
`test_csrf_token_required_for_cookie_authenticated_mutations`.

### Cabeceras
Aplicadas por el middleware de la API y también por Next.js:

```
Content-Security-Policy: default-src 'self'; script-src 'self'; …; frame-ancestors 'none'
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: geolocation=(self), camera=(self), microphone=(), payment=()
Strict-Transport-Security: max-age=31536000; includeSubDomains   (sólo con HTTPS)
```

### CORS
Lista blanca explícita en `BACKEND_CORS_ORIGINS`. Nunca `*`, porque las
peticiones llevan credenciales.

### Limitación de peticiones
| Punto | Límite por defecto |
|---|---|
| Acceso (por IP y por correo) | 5/min |
| Formulario público | 10/hora por IP |
| Recuperación de contraseña | 5/hora por IP |

Redis si está disponible; en su defecto, contador en proceso.

### Formulario público
- Campo trampa (*honeypot*) oculto: si viene relleno, se devuelve una respuesta
  normal y no se guarda nada.
- Soporte opcional para Cloudflare Turnstile.
- Un fallo del proveedor de captcha no bloquea el envío: se prefiere no perder un
  cliente potencial por una caída de terceros.

---

## Archivos

- **Subida prefirmada**: el navegador escribe directamente en el almacenamiento;
  los archivos no atraviesan la API.
- **Lista blanca de tipos** y de extensiones peligrosas rechazadas.
- **Tamaño máximo** configurable (64 MB por defecto).
- **Claves con prefijo de organización** (`org/<uuid>/…`): incluso una política
  de bucket mal configurada mantiene la separación.
- **Descarga prefirmada** con caducidad corta. Nada es públicamente direccionable.
- **Defensa contra recorrido de rutas** en el backend de disco local.

---

## Inyección y validación

| Vector | Control |
|---|---|
| SQL | SQLAlchemy con parámetros en todas las consultas; sin concatenación |
| XSS | React escapa por defecto; no se usa `dangerouslySetInnerHTML` salvo para JSON-LD generado en servidor |
| Recorrido de rutas | Claves saneadas y verificadas contra la raíz de almacenamiento |
| XXE | Los lectores de KML e ISO-XML usan `ElementTree` sin resolución de entidades externas |
| Desbordamiento geométrico | Validación de rango de coordenadas y de superficie mínima y máxima |

---

## Auditoría

`audit_logs` recoge, sin posibilidad de modificación:

- Accesos correctos y fallidos, cierres de sesión, cambios de contraseña.
- Alta, modificación y baja de cada entidad, con el conjunto de campos cambiados.
- Cambios de rol y de estado de usuario.
- Exportaciones y firmas del registro de tratamientos.
- IP y agente de usuario de cada operación.

`job_events` es un registro aparte, sólo de adición, del ciclo de vida de cada
trabajo. Nunca se actualiza ni se borra.

---

## Repaso frente al OWASP Top 10 (2021)

| | Riesgo | Tratamiento |
|---|---|---|
| A01 | Control de acceso roto | Alcance por tenant en el repositorio; matriz de permisos declarativa; pruebas cruzadas por recurso |
| A02 | Fallos criptográficos | Argon2id; TLS obligatorio en producción; sólo hashes de tokens en base de datos |
| A03 | Inyección | ORM parametrizado; validación con Pydantic; escapado en React |
| A04 | Diseño inseguro | Máquina de estados de trabajos en servidor; registro inmutable por diseño |
| A05 | Configuración insegura | Documentación en producción desactivada; cabeceras estrictas; aviso al arrancar si `SECRET_KEY` es el de ejemplo |
| A06 | Componentes vulnerables | `pip-audit` y `npm audit` en CI |
| A07 | Fallos de identificación | Rotación de refresh con detección de reutilización; bloqueo por intentos; mensajes uniformes |
| A08 | Integridad de datos | SHA-256 sobre los asientos del registro; auditoría de todas las mutaciones |
| A09 | Fallos de registro | Registro JSON estructurado con ID de correlación; auditoría persistente |
| A10 | SSRF | Única salida a red: la API meteorológica configurada, con URL fija |

---

## Antes de exponer el sistema

- [ ] `SECRET_KEY` con 64 caracteres aleatorios reales.
- [ ] `COOKIE_SECURE=true` y `COOKIE_SAMESITE=strict`.
- [ ] `ENVIRONMENT=production` (desactiva `/docs` y los mensajes detallados).
- [ ] `BACKEND_CORS_ORIGINS` con los dominios reales.
- [ ] Contraseña de base de datos cambiada y puerto no expuesto.
- [ ] Contraseña de la cuenta de plataforma cambiada tras el primer acceso.
- [ ] Certificado TLS activo y HSTS emitiéndose.
- [ ] Copias de seguridad automatizadas **y una restauración probada**.
- [ ] Registro de errores con alertas conectado.
- [ ] Credenciales del almacenamiento con permisos mínimos sobre un único bucket.
