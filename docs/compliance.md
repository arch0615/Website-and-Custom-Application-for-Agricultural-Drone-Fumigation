# Registro de tratamientos y control normativo

> **Alcance de este documento.** Describe qué implementa el sistema y, con la
> misma claridad, qué **no** cubre. La validación final de que los campos y los
> formatos satisfacen la normativa aplicable en su comunidad autónoma debe
> hacerla el asesor técnico o el agrónomo del cliente. El software recoge y
> conserva la información; no sustituye ese asesoramiento.

---

## 1. Por qué existe este módulo

La aplicación aérea de productos fitosanitarios es una actividad regulada. Toda
aplicación debe quedar anotada en el registro de tratamientos de la explotación,
y el aplicador debe estar en posesión del carné correspondiente. El encargo
original no mencionaba este requisito; se incorporó al alcance porque una
aplicación que gestiona trabajos de fumigación sin producir el registro deja al
cliente a medio camino de su obligación.

---

## 2. Controles previos al vuelo

Se ejecutan en `services/compliance.py::preflight()` y se aplican **en el
servidor** al iniciar un trabajo. La interfaz los muestra antes, pero no es la
que decide.

### Bloqueos (impiden iniciar la aplicación)

| Código | Condición |
|---|---|
| `no_operator` | El trabajo no tiene operador asignado |
| `operator_no_licence` | El operador no tiene número de licencia registrado |
| `operator_licence_expired` | La licencia caducó antes de la fecha del trabajo |
| `product_not_aerial` | El producto no está marcado como apto para aplicación aérea |
| `product_no_registration` | El producto carece de número de registro y no podría constar en el asiento |
| `product_crop_not_authorized` | El producto no está autorizado para el cultivo de la parcela |
| `dose_out_of_range` | La dosis está fuera del rango registrado para el producto |
| `phi_conflict` | El plazo de seguridad supera la fecha de recolección prevista |
| `drone_in_maintenance` | El dron está en mantenimiento |
| `drone_retired` | El dron está dado de baja |
| `drone_insurance_expired` | El seguro del dron ha vencido |
| `wind_above_limit` | El viento supera el límite operativo **y no se ha justificado** |

### Avisos (se registran, no bloquean)

| Código | Condición |
|---|---|
| `operator_licence_expiring` | La licencia caduca en menos de 30 días |
| `operator_licence_no_expiry` | La licencia no tiene fecha de caducidad registrada |
| `drone_maintenance_due` | El mantenimiento del dron está vencido |
| `tank_refills_needed` | El volumen previsto exige recargar el depósito |
| `wind_override` | Se ha aplicado por encima del límite con justificación |
| `no_product` / `no_drone` | El trabajo no tiene producto o dron asignado |

### Excepción por viento

Superar el límite no es imposible, pero sí explícito: exige un texto de
justificación que se guarda en el trabajo, se refleja en el histórico y aparece
destacado en la ficha. Es una decisión consciente y trazable, no un descuido.

---

## 3. Contenido del asiento

Cada trabajo completado genera automáticamente un `TreatmentRecord`. No existe
creación manual.

### Identificación

| Campo | Origen |
|---|---|
| `job_code` | Código secuencial del trabajo (`JOB-2026-0142`) |
| `parcel_name`, `parcel_cadastral_ref` | Parcela, copiados en el momento |
| `parcel_municipality`, `parcel_province` | Parcela |
| `parcel_geometry_snapshot` | Contorno **tal como estaba** al crear el trabajo |
| `customer_name` | Titular |
| `crop`, `crop_variety` | Parcela |
| `treated_area_ha` | Superficie real declarada por el operador |

### Producto

| Campo | Origen |
|---|---|
| `product_name` | Catálogo |
| `registration_number` | Catálogo — obligatorio para poder aplicar |
| `active_ingredient` | Catálogo |
| `dose`, `dose_unit` | Trabajo |
| `total_quantity_applied` | Volumen real, o dosis × superficie |
| `target_pest` | Trabajo |
| `application_method` | Siempre `AERIAL_UAS` |

### Aplicador y equipo

| Campo | Origen |
|---|---|
| `operator_name` | Usuario asignado |
| `operator_licence_number` | Perfil de operador (ROPO) |
| `operator_licence_expiry` | Perfil de operador |
| `drone_model`, `drone_registration` | Catálogo de flota |

### Momento y condiciones

| Campo | Origen |
|---|---|
| `start_at`, `end_at` | Marcas de tiempo reales de ejecución |
| `wind_speed_ms`, `wind_direction_deg` | Capturadas al iniciar, confirmadas por el operador |
| `temperature_c`, `humidity_pct` | Igual |

### Seguridad

| Campo | Origen |
|---|---|
| `buffer_distances_applied` | Zonas de la parcela con su distancia y superficie |
| `pre_harvest_interval_days` | Producto |
| `harvest_allowed_from` | Calculado: fin + plazo de seguridad |
| `reentry_interval_hours` | Producto |
| `reentry_datetime` | Calculado: fin + intervalo de reentrada |

---

## 4. Inmutabilidad e integridad

1. **Sin borrado.** No hay endpoint `DELETE`. Las pruebas verifican que devuelve
   404 o 405.
2. **Sin creación manual.** No hay endpoint `POST` de creación.
3. **Edición sólo antes de la firma.** Tras firmar, cualquier `PATCH` devuelve
   `409 record_signed`.
4. **Las correcciones no sobrescriben.** `POST /amend` crea un asiento nuevo que
   apunta al anterior mediante `amended_from_id` y marca el original con
   `superseded_at`. Ambos quedan consultables. El motivo es obligatorio y ha de
   tener al menos 10 caracteres.
5. **Huella de integridad.** `record_hash` es un SHA-256 sobre la serialización
   canónica de los campos legalmente relevantes. Las marcas de tiempo se
   normalizan a UTC y los decimales se redondean antes de firmar, para que el
   valor dependa del instante y no de la zona horaria de la sesión de base de
   datos. La ficha muestra «Integridad verificada» o «Integridad comprometida».
6. **Trabajo bloqueado.** Un trabajo completado o verificado no se puede eliminar
   (`409 job_legally_locked`), y uno verificado no admite modificación alguna.

> **Nota honesta sobre el hash.** El SHA-256 detecta modificaciones accidentales
> o hechas por fuera de la aplicación. **No** es una firma electrónica
> cualificada: quien tenga acceso de escritura a la base de datos podría
> recalcularlo. Si el cliente necesita valor probatorio pleno frente a terceros,
> hace falta firma electrónica cualificada o sellado de tiempo de un prestador
> reconocido. Es una ampliación, no algo que el sistema afirme tener.

---

## 5. Documentos que se generan

| Documento | Ruta | Uso |
|---|---|---|
| Certificado de tratamiento | `GET /treatment-records/{id}/certificate` | Un tratamiento; se entrega al titular |
| Cuaderno de campo | `GET /treatment-records/export/field-notebook` | Recopilación por periodo o parcela |
| Exportación CSV | `GET /treatment-records/export/csv` | Hoja de cálculo, 31 columnas |
| Exportación GeoJSON | `GET /treatment-records/export/geojson` | Superficies tratadas para SIG |

Los dos primeros se generan como HTML con hoja de estilos de impresión: «Guardar
como PDF» del navegador produce el documento. Se evita así una dependencia de
binario PDF en el despliegue.

---

## 6. Lo que este sistema NO hace

Enumerado explícitamente para que no haya expectativas equivocadas:

1. **No envía datos a ningún registro oficial.** La exportación CSV está pensada
   para carga manual. La integración automática con el registro autonómico
   correspondiente requiere conocer su especificación concreta y no está
   implementada.
2. **No valida contra el registro oficial de productos.** El catálogo de
   productos lo mantiene el cliente. El sistema comprueba coherencia interna
   (rango de dosis, cultivo autorizado, plazo de seguridad), no que esos datos
   coincidan con la autorización vigente del Ministerio.
3. **No gestiona las derogaciones de aplicación aérea.** La aplicación aérea de
   fitosanitarios está sujeta a autorización específica. El sistema asume que el
   cliente ya cuenta con ella; no la tramita ni la verifica.
4. **No calcula bandas de seguridad automáticamente.** Las dibuja y las descuenta
   de la superficie tratable, pero la distancia la introduce el usuario según la
   etiqueta del producto y la normativa local.
5. **No es firma electrónica cualificada.** Ver la nota del apartado 4.
6. **No sustituye al asesor.** El sistema recoge lo que se le indica. Que el
   tratamiento sea el correcto para la plaga y el cultivo es una decisión
   agronómica.

---

## 7. Verificación pendiente con el cliente

Antes de la puesta en producción conviene revisar con el asesor del cliente:

- [ ] Que los campos del apartado 3 cubren lo exigido en su comunidad autónoma.
- [ ] El formato esperado por el registro autonómico, si se quiere automatizar.
- [ ] Los plazos de conservación aplicables (afectan a la política de borrado).
- [ ] Si se requiere firma electrónica cualificada.
- [ ] Si procede registrar el número de autorización de aplicación aérea por
      tratamiento (hoy no existe ese campo; añadirlo es trivial).

---

## 8. Protección de datos

- Los datos de los formularios públicos se recogen con consentimiento explícito,
  y se guarda la marca de tiempo y la IP como evidencia.
- El consentimiento comercial es independiente y opcional.
- Los registros de tratamiento se conservan **con independencia de una solicitud
  de supresión**, por obligación legal. Esto debe reflejarse en la política de
  privacidad, y así consta en la que acompaña al sitio.
- Existe exportación completa de los datos de una organización para atender el
  derecho de portabilidad.
