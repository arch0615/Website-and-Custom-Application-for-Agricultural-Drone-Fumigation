# Guion del vídeo explicativo

**Formato:** grabación de pantalla con locución en castellano.
**Duración:** 10–12 minutos el vídeo completo, más tres cápsulas por rol.
**Datos:** ejecute `make seed` antes de grabar; los datos de demostración están
pensados para que todas las pantallas tengan contenido realista.

> Este documento es el guion. La grabación la realiza el cliente o el equipo de
> entrega con su propia marca y su propia voz.

---

## Preparación

- [ ] `make up && make migrate && make seed`
- [ ] Navegador limpio, sin extensiones, ventana a 1920×1080
- [ ] Zoom del navegador al 110% (el texto debe leerse en móvil)
- [ ] Prepare un segundo dispositivo o el modo responsive para la parte de campo
- [ ] Cuentas: `admin@agrodron.example`, `operador2@agrodron.example`,
      `cliente@coopsegria.example` — contraseña `Demo1234!`

---

## Bloque 1 · Presentación y acceso (0:00 – 1:15)

**Pantalla:** página de inicio del sitio público, desplazamiento pausado.

> «Esta es la aplicación de gestión de tratamientos con drones. Tiene dos
> partes: el sitio web público, que ve cualquier agricultor que busque el
> servicio, y el área privada, donde el equipo gestiona el trabajo y los
> clientes consultan sus tratamientos.
>
> Empecemos por el área privada.»

**Acción:** clic en «Acceso clientes» → login como `admin@agrodron.example`.

> «Al entrar, el panel resume los últimos treinta días: hectáreas tratadas,
> trabajos completados, trabajos abiertos y superficie gestionada. Cada
> indicador es pulsable y lleva directamente a la lista correspondiente.
>
> Arriba aparecen las alertas: aquí vemos una licencia de operador próxima a
> caducar y varios registros pendientes de firma. Volveremos a ellos.»

---

## Bloque 2 · Parcelas (1:15 – 3:30)

**Pantalla:** Parcelas → vista tabla.

> «Todo empieza por la parcela. Aquí están las parcelas gestionadas, con su
> superficie real, el cultivo y el cliente.»

**Acción:** cambiar a vista **Mapa**.

> «La vista de mapa muestra todos los contornos. Un clic abre la parcela.»

**Acción:** abrir «La Plana Alta».

> «Fíjense en un detalle importante: hay dos superficies. La total, y la
> **tratable**. La diferencia es la banda de seguridad perimetral, que aparece en
> naranja sobre el mapa. Ese retranqueo se descuenta antes de tratar, no
> después, y aparecerá en el registro.»

**Acción:** Parcelas → Nueva parcela.

> «Para crear una parcela nueva, se dibuja sobre la ortofoto. Cada toque añade un
> vértice; se pueden arrastrar para ajustar y tocar para eliminar. La superficie
> se calcula en tiempo real.»

**Acción:** dibujar un cuadrilátero, mostrar el área, rellenar nombre y cultivo.

> «Si ya tiene los contornos en SIGPAC o en su software agronómico, no hace falta
> dibujarlos.»

**Acción:** Parcelas → Importar. Mostrar la pantalla.

> «Se sube el archivo, la aplicación propone la correspondencia entre las
> columnas del archivo y los campos de la parcela, y muestra qué va a importar,
> marcando las geometrías no válidas y las que se solapan con parcelas que ya
> existen. Nada se guarda hasta confirmar.»

---

## Bloque 3 · Prescripción (3:30 – 5:15)

**Acción:** parcela → pestaña Prescripciones → abrir una existente.

> «Un mapa de prescripción indica qué dosis aplicar en cada zona. Aquí se ve la
> distribución por colores, del verde —dosis baja— al rojo —dosis alta—, junto
> con la superficie de cada rango.
>
> A la derecha, las estadísticas. La dosis media está **ponderada por
> superficie**: una zona de diez hectáreas pesa diez veces más que una de una.»

**Acción:** Nueva prescripción → pestaña «Dosis uniforme».

> «Si no trabaja con dosis variable, basta con una dosis uniforme: se introduce
> el valor y la aplicación calcula el volumen total sobre la superficie tratable.»

**Acción:** cambiar a «Desde archivo», subir un GeoJSON, previsualizar.

> «Con dosis variable, se sube el archivo y la aplicación lo analiza antes de
> guardar nada: detecta qué columna contiene la dosis, recorta las zonas que se
> salen de la parcela y avisa si la cobertura es insuficiente.»

**Acción:** en una prescripción guardada, mostrar los botones de exportación.

> «Y se exporta en el formato que consume la controladora del dron.»

---

## Bloque 4 · Crear un trabajo (5:15 – 7:00)

**Acción:** Trabajos → Nuevo trabajo.

> «Con la parcela y la prescripción listas, se crea el trabajo.
>
> Al elegir la parcela, la aplicación muestra la superficie tratable, ya
> descontadas las bandas. Propone la prescripción activa. Y al elegir el
> producto…»

**Acción:** seleccionar un producto no autorizado para el cultivo de la parcela.

> «…comprueba que esté autorizado para ese cultivo. Aquí no lo está, y lo dice
> antes de programar nada, no cuando el operador ya está en la parcela.»

**Acción:** corregir a un producto válido, poner una dosis fuera de rango.

> «Lo mismo con la dosis: fuera del rango autorizado, aviso inmediato.»

**Acción:** corregir, asignar operador y dron, crear el trabajo.

> «Se asigna fecha, operador y dron. Si esa persona o ese dron ya tienen trabajo
> en esa franja, la aplicación lo detecta y lo dice. Se puede programar
> igualmente, pero quedará constancia.»

---

## Bloque 5 · Ejecución en campo (7:00 – 9:00)

**Acción:** cambiar a vista móvil. Login como `operador2@agrodron.example` →
**Mi jornada**.

> «Esta es la pantalla que usa el piloto, desde el móvil y en la parcela. Los
> trabajos del día, en orden, con hora, superficie, producto y dron. Botones
> grandes, porque se usa a pleno sol y a veces con guantes.»

**Acción:** abrir un trabajo programado → **Iniciar aplicación**.

> «Antes de empezar, la lista de comprobación: licencia en vigor, producto
> correcto, depósito cargado y condiciones aceptables. Los cuatro son
> obligatorios.
>
> Debajo, las condiciones meteorológicas. La aplicación las consulta
> automáticamente para la ubicación de la parcela y el operador las confirma o
> las corrige con lo que mide en campo.»

**Acción:** subir el viento por encima del límite.

> «Y aquí está el control que más le va a ahorrar disgustos. Si el viento supera
> el límite operativo configurado, no se puede iniciar sin escribir una
> justificación. Esa justificación queda registrada de forma permanente.»

**Acción:** justificar, iniciar. Mostrar el estado «en curso».

> «Una vez iniciado, el trabajo queda en ejecución, con la hora exacta y las
> condiciones registradas.»

**Acción:** **Finalizar aplicación** → introducir una superficie un 40% menor.

> «Al terminar, el operador introduce la superficie realmente tratada. Si difiere
> más de un diez por ciento de la prevista, hay que explicar por qué. Y puede
> generar automáticamente un trabajo de seguimiento con lo que ha quedado
> pendiente.»

**Acción:** justificar, marcar seguimiento, finalizar.

> «Y con eso, el registro de tratamiento ya está hecho.»

---

## Bloque 6 · Registro de tratamientos (9:00 – 11:00)

**Acción:** volver a escritorio, `admin@agrodron.example` → Registro → abrir el
asiento recién creado.

> «Este es el asiento que la aplicación acaba de generar sola. Contiene todo lo
> que una inspección va a preguntar: titular y parcela con su referencia
> catastral, producto con su número de registro y materia activa, dosis y
> cantidad total, operador con su número de licencia, aeronave con su matrícula,
> condiciones meteorológicas en el momento de la aplicación, bandas de seguridad
> aplicadas y plazos de seguridad y de reentrada calculados.
>
> Nadie ha tecleado esto: sale del trabajo.»

**Acción:** **Firmar registro**.

> «El responsable lo revisa y lo firma. A partir de ese momento no se puede
> modificar, y la aplicación calcula un código de integridad que permite detectar
> cualquier cambio posterior hecho por fuera del sistema.»

**Acción:** **Rectificar**, escribir un motivo.

> «¿Y si hay un error? No se borra nada. Se crea una rectificación que sustituye
> al asiento anterior, con el motivo, y ambos quedan enlazados y consultables.
> Así es como debe funcionar un registro.»

**Acción:** botón **Certificado**, mostrar el documento.

> «De cada tratamiento sale su certificado, listo para entregar al titular.»

**Acción:** volver a Registro → **Cuaderno de campo**.

> «Y de todo el periodo, el cuaderno de campo. Esto es lo que se imprime cuando
> llega una inspección. Antes eran horas de hoja de cálculo; ahora son dos
> clics.»

---

## Bloque 7 · Cliente y sitio web (11:00 – 12:00)

**Acción:** ventana privada, login como `cliente@coopsegria.example`.

> «El agricultor entra con su propia cuenta y ve **sólo** lo suyo: sus parcelas,
> el estado de sus trabajos y sus registros de tratamiento, que puede descargar
> cuando quiera. También puede solicitar un tratamiento nuevo, que llega al
> equipo como borrador para revisar.»

**Acción:** sitio público → /contacto → recorrer el formulario.

> «Y desde el sitio web, cualquier agricultor puede pedir presupuesto. El
> formulario va por pasos y llega directamente a la bandeja de solicitudes.»

**Acción:** volver a admin → Solicitudes → **Convertir en cliente**.

> «Desde ahí, una solicitud ganada se convierte en cliente con un clic, y se le
> envía su invitación de acceso. El círculo se cierra.
>
> Eso es todo. Cualquier duda, la guía del administrador desarrolla cada apartado
> paso a paso.»

---

## Cápsulas por rol

### Para operadores (2:30)
Bloque 5 completo, precedido de 20 segundos de acceso desde el móvil y seguido de
20 segundos mostrando dónde consultar el registro que acaban de generar.

### Para clientes (2:00)
Bloque 7 primera mitad, ampliado: acceso, panel propio, ficha de una parcela,
seguimiento de un trabajo, descarga de un certificado y solicitud de tratamiento.

### Para administración (3:00)
Configuración inicial: Ajustes, alta de productos —insistiendo en el número de
registro y los cultivos autorizados—, alta de drones con la caducidad del seguro,
e invitación de un operador con su licencia.

---

## Notas de grabación

- Hable despacio: la mayoría de espectadores lo verán una sola vez.
- No lea la pantalla; explique **por qué** importa lo que se ve.
- Los bloqueos normativos son el argumento de venta del producto. Muéstrelos
  fallando de verdad, no los evite.
- Si algo va mal durante la grabación, repita el bloque entero: los cortes a
  media frase se notan.
- Añada subtítulos: muchos lo verán sin sonido.
