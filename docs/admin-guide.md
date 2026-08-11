# Guía del administrador

Esta guía está escrita para la persona que gestiona el día a día de la
aplicación. No hace falta ningún conocimiento técnico.

---

## Índice

1. [Primeros pasos](#1-primeros-pasos)
2. [Usuarios y permisos](#2-usuarios-y-permisos)
3. [Clientes](#3-clientes)
4. [Parcelas](#4-parcelas)
5. [Mapas de prescripción](#5-mapas-de-prescripción)
6. [Productos y flota](#6-productos-y-flota)
7. [Trabajos](#7-trabajos)
8. [Ejecución en campo](#8-ejecución-en-campo)
9. [Registro de tratamientos](#9-registro-de-tratamientos)
10. [Solicitudes del sitio web](#10-solicitudes-del-sitio-web)
11. [Panel de control](#11-panel-de-control)
12. [Ajustes](#12-ajustes)
13. [Preguntas frecuentes](#13-preguntas-frecuentes)

---

## 1. Primeros pasos

### Acceder
Vaya a **su-dominio.com/acceso** e introduzca su correo y contraseña. Si es la
primera vez, habrá recibido una invitación por correo: pulse el enlace y cree su
contraseña.

### Orden recomendado de configuración

1. **Ajustes** → complete los datos de la empresa (aparecen en los certificados).
2. **Productos** → registre los fitosanitarios que utiliza.
3. **Drones** → dé de alta su flota.
4. **Usuarios** → invite a los operadores, con su número de licencia.
5. **Clientes** → cree los titulares de las explotaciones.
6. **Parcelas** → dibuje o importe los contornos.

Dedique un rato al paso 2: los datos del producto son los que la aplicación
usará para bloquear tratamientos incorrectos y para rellenar el registro.

---

## 2. Usuarios y permisos

### Invitar a alguien
**Usuarios → Invitar usuario.** Indique nombre, correo y rol. Recibirá un correo
con un enlace válido durante 7 días para crear su contraseña.

### Qué puede hacer cada rol

| Rol | Para quién | Puede |
|---|---|---|
| **Administrador** | Gerencia, oficina técnica | Todo |
| **Operador** | Pilotos | Ejecutar trabajos, gestionar parcelas; no gestiona usuarios ni firma el registro |
| **Cliente** | Agricultores | Ver **sólo** sus parcelas, trabajos y registros; solicitar tratamientos |
| **Consulta** | Asesores, gestoría | Ver todo sin modificar nada |

> Un usuario **Cliente** debe vincularse a un titular. Verá exclusivamente los
> datos de ese titular: es el mecanismo que impide que un agricultor vea las
> parcelas de otro.

### Operadores: la licencia importa
Al invitar a un operador, rellene su **número de licencia (ROPO)** y su
**caducidad**. La aplicación:

- avisa en el panel 30 días antes del vencimiento;
- **impide iniciar cualquier tratamiento** con la licencia caducada.

No es una molestia: es exactamente lo que le protege en una inspección.

### Dar de baja
**Usuarios → Desactivar.** El acceso se corta al instante y se cierran sus
sesiones. Sus registros históricos se conservan íntegros. No puede desactivarse
al último administrador activo.

---

## 3. Clientes

Un **cliente** es el titular de una explotación. **Clientes → Nuevo cliente**.

Puede crear también su acceso: **Usuarios → Invitar usuario**, rol *Cliente*, y
seleccione el titular.

Cuando llega una solicitud desde el sitio web, hay un atajo mejor: ver el
apartado [Solicitudes](#10-solicitudes-del-sitio-web).

---

## 4. Parcelas

### Dibujar una parcela
**Parcelas → Nueva parcela.**

1. Cambie a la vista **Satélite** (botón arriba a la izquierda del mapa).
2. Toque el mapa para colocar cada vértice del contorno.
3. Arrastre un vértice para ajustarlo; tóquelo para eliminarlo.
4. La superficie se muestra en tiempo real mientras dibuja.
5. Rellene el nombre y, si los tiene, cultivo, variedad y referencia catastral.
6. **Guardar parcela.**

> La **fecha de recolección prevista** no es decorativa: sirve para avisar cuando
> el plazo de seguridad de un producto no cabe antes de la cosecha.

### Importar desde SIGPAC o su software
**Parcelas → Importar.** Admite GeoJSON, KML, KMZ y shapefile comprimido en
`.zip`.

1. Seleccione el archivo y pulse **Analizar archivo**.
2. Indique qué columna del archivo corresponde a cada campo (la aplicación
   propone una correspondencia automática que suele acertar).
3. Revise la lista: se marcan las geometrías no válidas y las que se solapan con
   parcelas ya existentes.
4. Desmarque lo que no quiera importar y pulse **Importar**.

Nada se guarda hasta que confirma.

### Bandas de seguridad
Los retranqueos a cursos de agua, viviendas o caminos se dibujan sobre la parcela
y **se descuentan de la superficie tratable**.

**Parcela → pestaña Zonas → Añadir banda.** Indique la distancia en metros y el
motivo.

A partir de ese momento, la parcela muestra dos superficies: la total y la
tratable. Los trabajos nuevos usarán la tratable, y el registro reflejará las
bandas aplicadas.

### Modificar un contorno
**Parcela → editar geometría.** La versión anterior se archiva automáticamente,
de modo que los tratamientos ya ejecutados siguen refiriéndose a la superficie
que realmente se trató. No se puede modificar mientras hay un trabajo en
ejecución.

---

## 5. Mapas de prescripción

Un mapa de prescripción indica qué dosis aplicar en cada zona de la parcela.

### Dosis uniforme (lo más habitual)
**Parcela → Prescripciones → Nueva → pestaña «Dosis uniforme».** Introduzca la
dosis y guarde. La aplicación calcula el volumen total.

### Desde archivo (dosis variable)
**Pestaña «Desde archivo».** Suba el mapa de su servicio de agronomía (GeoJSON,
shapefile, KML, GeoTIFF o ISO-XML).

1. **Previsualizar.** Se muestran las zonas, la dosis mínima, máxima y media, la
   cobertura sobre la parcela y los avisos detectados.
2. Si la dosis no se ha detectado bien, elija la columna correcta en «Campo con
   la dosis» y vuelva a previsualizar.
3. **Guardar prescripción.**

Las zonas que quedan fuera de la parcela se recortan automáticamente.

### Versiones
Cada prescripción nueva de una misma parcela crea una versión. La última pasa a
ser la **activa**, y es la que se propone al crear un trabajo. Las anteriores se
conservan porque hay tratamientos que las referencian.

### Exportar al dron
En la ficha de la prescripción: **GeoJSON** o **ISO-XML**.

> Compruebe con su equipo que el formato exportado se carga correctamente en su
> controladora antes de la primera campaña. Si su fabricante requiere otro
> formato, comuníquelo: añadirlo es sencillo.

---

## 6. Productos y flota

### Productos
**Productos → Nuevo producto.** Los campos que más importan:

| Campo | Por qué importa |
|---|---|
| **Nº de registro** | Sin él, la aplicación **no deja aplicar**: no podría constar en el registro |
| **Cultivos autorizados** | Si el cultivo de la parcela no está en la lista, se bloquea el tratamiento |
| **Dosis mínima y máxima** | Una dosis fuera de rango bloquea el inicio |
| **Plazo de seguridad** | Se compara con la fecha de recolección prevista |
| **Intervalo de reentrada** | Se calcula y se comunica al cliente |
| **Aplicación aérea autorizada** | Si se desmarca, ningún trabajo con ese producto podrá iniciarse |

Deje «Cultivos autorizados» vacío sólo si el producto vale para cualquier cultivo.

### Drones
**Drones → Nuevo dron.** Registre matrícula, capacidad de depósito, anchura de
trabajo y, sobre todo, **caducidad del seguro**: un seguro vencido bloquea el
inicio del trabajo.

La aplicación acumula automáticamente las horas de vuelo.

---

## 7. Trabajos

### Crear un trabajo
**Trabajos → Nuevo trabajo.**

1. **Parcela.** Se muestra la superficie tratable ya descontadas las bandas.
2. **Prescripción.** Se propone la activa; puede cambiarla o dejarlo en dosis fija.
3. **Producto y dosis.** Si la dosis se sale del rango o el producto no está
   autorizado para el cultivo, lo verá aquí, antes de programar.
4. **Fecha, operador y dron.**
5. **Crear trabajo.**

### Estados

| Estado | Significado |
|---|---|
| **Borrador** | En preparación; se puede eliminar |
| **Programado** | Con fecha y operador asignados |
| **En ejecución** | El operador ha iniciado la aplicación |
| **En espera** | Pausado por un motivo registrado |
| **Completado** | Terminado; **ha generado el registro de tratamiento** |
| **Verificado** | Revisado por el responsable; ya no admite cambios |
| **Cancelado** | Anulado con motivo |

### Conflictos de agenda
Si asigna un operador o un dron que ya tiene otro trabajo en esa franja, la
aplicación lo avisa y muestra cuál. Puede programarlo igualmente si es
intencionado: quedará constancia de que se forzó.

### Lote y repetición
- **Varias parcelas a la vez:** seleccione parcelas y cree un trabajo por cada una.
- **Repetitivo:** un trabajo cada N días hasta una fecha.

---

## 8. Ejecución en campo

Esta parte la usa el operador desde el móvil.

### Su jornada
**Mi jornada** muestra los trabajos del día en orden, con hora, superficie,
producto y dron.

### Iniciar una aplicación
Abra el trabajo y pulse **Iniciar aplicación**.

1. **Lista de comprobación:** licencia en vigor, producto correcto, depósito
   cargado y condiciones aceptables. Los cuatro son obligatorios.
2. **Condiciones:** la aplicación propone viento, temperatura y humedad
   consultados automáticamente; el operador los confirma o corrige.
3. **Posición:** un toque en «Registrar posición» guarda las coordenadas.
4. **Iniciar.**

Si algo lo impide (licencia caducada, producto no autorizado, seguro vencido…),
el botón aparece bloqueado y **el motivo concreto** se muestra en pantalla.

### Viento por encima del límite
Si el viento supera el límite configurado, hay que escribir una justificación.
Queda registrada de forma permanente en el trabajo y visible en su ficha. Es una
decisión consciente, no un descuido.

### Finalizar
**Finalizar aplicación.** Introduzca la superficie realmente tratada y, si lo
sabe, el volumen aplicado.

- Si la superficie difiere más de un 10% de la prevista, se pide el motivo.
- Si queda superficie sin tratar, puede crear automáticamente un trabajo de
  seguimiento para el resto.

Al finalizar, **el registro de tratamiento se genera solo**.

---

## 9. Registro de tratamientos

### Qué es
El asiento obligatorio de cada aplicación. Se crea automáticamente al finalizar
un trabajo, con producto, número de registro, dosis, superficie, operador,
aeronave y condiciones meteorológicas.

### Firmar
**Registro → abrir un asiento → Firmar registro.**

Antes de firmar puede corregir pequeños datos. **Después de firmar, no.** El
sistema calcula un código de integridad que permite detectar cualquier
modificación posterior.

Revise y firme con regularidad: el panel avisa de los asientos pendientes.

### Corregir un registro firmado
**Rectificar.** Se crea un asiento nuevo que sustituye al anterior; ambos se
conservan enlazados, con el motivo de la rectificación. Nada se borra jamás.

### Documentos
- **Certificado** — de un tratamiento, para entregar al titular.
- **Cuaderno de campo** — recopilación por periodo o parcela, para inspección.
- **Exportar CSV** — para hoja de cálculo o para la gestoría.

Certificado y cuaderno se abren en el navegador: use **Imprimir → Guardar como
PDF**.

---

## 10. Solicitudes del sitio web

Cada formulario enviado desde la web llega a **Solicitudes**, con su referencia.

### Flujo
**Nueva → Contactada → Presupuestada → Ganada / Perdida.** Cambie el estado desde
la ficha y añada notas internas del seguimiento.

### Convertir en cliente
En una solicitud ganada, **Convertir en cliente**: crea la ficha de cliente con
los datos del formulario y, si lo marca, envía una invitación para que el
agricultor acceda a su área privada.

---

## 11. Panel de control

Lo primero al entrar. Cada indicador es pulsable y lleva a la lista
correspondiente.

**Alertas** que verá arriba:
- Licencias de operador por caducar o caducadas.
- Mantenimientos y seguros de dron vencidos.
- Registros pendientes de firma.
- Trabajos que han superado su fecha prevista.

Cada rol ve su propio panel: el operador, su jornada; el cliente, sus parcelas y
tratamientos.

---

## 12. Ajustes

**Ajustes** reúne los datos de la empresa (que aparecen en los certificados) y
los parámetros operativos:

| Parámetro | Efecto |
|---|---|
| **Límite de viento** | Por encima, iniciar exige justificación registrada |
| **Banda de seguridad por defecto** | Retranqueo propuesto al crear parcelas |
| **Prefijo de código** | `JOB` produce `JOB-2026-0001` |
| **Zona horaria** | Afecta a toda la programación |

---

## 13. Preguntas frecuentes

**No me deja iniciar un trabajo.**
Es intencionado. Abra el trabajo: el aviso indica exactamente qué falla. Suele
ser la licencia del operador, el producto no autorizado para ese cultivo, la
dosis fuera de rango o el seguro del dron.

**He borrado una parcela por error.**
Se envía a la papelera y puede restaurarla durante 30 días desde el listado
activando «incluir eliminadas».

**Un cliente ve parcelas que no son suyas.**
Su usuario no está vinculado al titular correcto. **Usuarios → editar →** revise
el titular vinculado.

**La superficie que calcula no coincide con la mía.**
Compruebe si la parcela tiene bandas de seguridad: la aplicación muestra la
superficie total y la tratable por separado, y los trabajos usan la segunda.

**Necesito el registro de toda la campaña para una inspección.**
**Registro →** fije el periodo → **Cuaderno de campo** → imprimir a PDF.

**¿Puedo cambiar un trabajo ya verificado?**
No, por diseño. Si el dato es incorrecto, rectifique el registro de tratamiento
asociado: quedará constancia del cambio y del motivo.

**He olvidado la contraseña.**
En la pantalla de acceso, «¿Ha olvidado su contraseña?». El enlace caduca en 60
minutos.
