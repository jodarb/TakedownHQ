# Changelog

Cambios de cada versión de TakedownHQ. El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y las versiones, [Versionado Semántico](https://semver.org/lang/es/).

Cada versión indica en **Al actualizar** lo que haya que hacer a mano. El procedimiento general está en [docs/INSTALACION.md](docs/INSTALACION.md#actualización).

## [Sin publicar]

### Al actualizar

- **Usuario inicial `admin` / `admin`.** En una instalación nueva sin `MASTER_PASSWORD`, el master inicial es ahora `admin` con la contraseña `admin` (antes, `master` con una contraseña generada). Las instalaciones que ya tienen un master no cambian. Si tu `.env` copia el ejemplo antiguo, `MASTER_USERNAME=master` se mantiene.

### Documentación

- El README lleva capturas de la ficha de un activo, sus vías de takedown, su caso y la lista de activos (`docs/captura-*.png`, hechas con datos ficticios).

### Usuarios

- Mientras el usuario use la contraseña por defecto, la cabecera muestra un aviso bajo el logo con «Cambiar contraseña», y el log del backend lo recuerda en cada arranque. Cámbiala antes de pasar a producción.

### Casos de takedown

- **Casos y solicitudes** (nuevo): cada activo puede tener un caso con sus solicitudes de retirada a cada vía (canal, texto, evidencias adjuntas, referencia del proveedor y estado: borrador, enviada, con acuse, resuelta, rechazada o sin respuesta) y la cronología de cada una (cambios de estado, respuestas y notas, con autor). El envío es manual: la app lo registra.
- «Crear solicitud» en cada vía de takedown, que además muestra las solicitudes que ya tiene. Caja «Caso» en el detalle del activo y pestaña «Casos» con filtros.
- Las evidencias pasan a la caja «Caso»: se anexan al caso (y se pueden subir aunque el caso aún no esté abierto), en lugar de tener una caja propia.
- Al enviar la primera solicitud, el caso sugiere pasar el activo a «Solicitado». Al pasar el activo a Retirado o Descartado, se pregunta si cerrar también el caso.

### Herramientas

- **Detección de plataforma** (nueva, solo URLs, sin red): al registrar una URL, rellena «Plataforma» con el proveedor del catálogo cuyo dominio de servicio coincide con el host o, si no hay, con una lista integrada de plataformas conocidas (Google Drive, Firebase, GitHub Pages, Netlify, Telegram…). Nunca cambia una plataforma ya puesta.

### Vías de takedown

- Las URLs de una plataforma conocida que no está en el catálogo tienen ya su vía de plataforma, con la propuesta de alta con el dominio del servicio (`drive.google.com`, no `google.com`), y ya no proponen registrar el dominio de la plataforma como activo.

### Interfaz

- El estado se cambia en el diagrama del ciclo de vida: al pasar el cursor por un estado se ve con una flecha animada el cambio que se haría, y al pulsarlo se abre una ventana para añadir una nota y confirmar o cancelar. Desaparece la caja «Cambiar estado» y la cabecera del activo ocupa todo el ancho; el aviso de «¿Sigue en línea?» pasa a la caja del ciclo de vida. El historial de estados, más estrecho, va junto al ciclo de vida y con su mismo alto, y «Detalles» ocupa todo el ancho, en 2 columnas con título: «Dato del artefacto» a la izquierda y, a la derecha, «Dato del estado» (fechas) y «Dato del proveedor» (plataforma, registrador, registro del TLD y hosting).
- Al crear una solicitud, el canal se elige en un solo desplegable (email, formulario web, web o teléfono) y su valor se rellena con el que ya conoce la vía (p. ej. el buzón de abuso del registrador en el «Para»), editable.
- «Email manual» admite arrastrar o adjuntar el correo ya enviado (`.eml`): rellena destinatarios, asunto, texto y fecha de envío, y marca las evidencias que iban adjuntas. El correo no se guarda.
- En la auditoría, las acciones de casos y solicitudes tienen ya su nombre.
- README con el mismo formato que el de IntelChecker; la instalación en un servidor y la operación pasan a [docs/INSTALACION.md](docs/INSTALACION.md).
- **Auditoría con página propia** (cabecera → «Auditoría», solo admins y masters), con cuatro registros: actividad (activos, herramientas, casos, IOCs…), administración (cambios de configuración), usuarios (altas, cambios, contraseñas y autenticación) y acceso (cada petición a la API, como el `access.log` de Apache). Filtros por periodo, usuario, IP, texto, acción, resultado, método y código; el de acceso se descarga en formato de Apache. «Descargar registros» baja cualquiera de los cuatro, o todos en un ZIP, entero o en un rango de fechas, sin límite de líneas (acceso en formato de Apache, el resto en JSON Lines). La pestaña de auditoría de Usuarios desaparece (sus enlaces llevan a la nueva página).
- Configuración → General: días que se guarda el registro de acceso (30 por defecto).
- Los dominios también detectan la plataforma (p. ej. `banco.netlify.app` → Netlify): «Plataforma» aparece en su detalle y la vía de la plataforma va la primera.
- Los dominios que son subdominios muestran también el árbol de dominio, con su dominio registrado y el botón «+» para darlo de alta.
- Al crear una solicitud se pueden anexar ficheros nuevos: se guardan como evidencias del caso y quedan adjuntos a la solicitud.
- El correo `.eml` usado para rellenar una solicitud se guarda también como evidencia del caso.
- En las URLs, «Dominio» se muestra como un árbol: del dominio registrado hacia abajo, nivel a nivel, hasta el host de la URL, sin etiquetas: el nombre enlaza al activo si ya existe y, si no, un botón «+» lo da de alta.
- Nueva estética, común a todos los proyectos (la de IntelChecker): paleta pizarra azulada con primario azul, nombre «TAKEDOWNHQ» a dos tonos con el lema, Configuración y Usuarios a la derecha de la cabecera y Activos, Proveedores e IOCs como pestañas debajo. La fuente de la interfaz pasa a ser la del sistema.

## [1.0.0] - Sin publicar

Primera versión pública.

### Al actualizar (desde una instalación anterior a la 1.0)

- **Puertos en `.env`: solo el número.** Postgres y Redis se publican ya siempre en `127.0.0.1`, y la web de producción en `FRONTEND_BIND` (`127.0.0.1` por defecto). Si tenías `127.0.0.1:5432` o similar en `FRONTEND_PORT`, `POSTGRES_EXPOSE_PORT` o `REDIS_EXPOSE_PORT`, deja solo el puerto.
- **En un servidor, pasa al modo de producción:** añade `COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml` a `.env`, y comprueba que `POSTGRES_PASSWORD` está definida (es obligatoria en producción).
- **Proxy inverso:** ya no hace falta `proxy_set_header Host localhost` ni las cabeceras de WebSocket. Usa `proxy_set_header X-Forwarded-For $remote_addr;` para que la auditoría registre la IP real (ejemplo en [docs/INSTALACION.md](docs/INSTALACION.md#4-acceso-a-la-web)).

### Activos y ciclo de vida

- Alta de dominios y URLs, con normalización y valores *defanged* (`hxxps://ejemplo[.]com`). Alta rápida desde la barra lateral.
- Clientes, naturaleza del activo (registro malicioso, sitio comprometido, abuso de plataforma) y ciclo de vida: detectado → confirmado → solicitado → retirado, con las ramas rechazado, reactivado y descartado.
- Historial de estado, cliente y naturaleza con hora UTC y autor. ID visible incremental e inmutable (`#12`), garantizado en la base de datos.
- Lista virtualizada con filtros en la URL, orden en el servidor por cualquier columna y acciones en masa: estado, cliente, naturaleza, notas, evidencias, apagar o reanudar periódicas y borrado con confirmación escrita.
- Evidencias por activo con SHA-256, que se descargan siempre como adjunto y nunca se abren en el navegador.

### Herramientas

- WHOIS (RDAP) con registrador, contacto de abuso y operador del registro del TLD; registros DNS; hosting (IP, ASN, red, país, CDN y abuso); subdominios por Certificate Transparency.
- Webs y capturas: captura de pantalla, redirecciones, detección de cambios entre visitas, análisis de phishing (datos que pide, adónde los envía, indicadores de kit) y certificado TLS con dominios hermanos.
- «¿Sigue en línea?» (DNS, estado RDAP y web), con sugerencia de «Retirado» y paso automático a «Reactivado» cuando un activo retirado vuelve.
- Descubrimiento de rutas con diccionario editable y captura bajo demanda de cada ruta.
- Contenido descargable en URLs: tipo real por firma, hashes y guardado como evidencia sin abrirlo (con soporte de Google Drive y Dropbox).
- Disparadores al registrar y al cambiar de estado, una vez o periódicos; periódicas por activo con prioridad del ajuste del activo y apagado por cierre o por inactividad.
- Lista común de dominios legítimos que las herramientas no tratan como sospechosos.

### Seguridad operativa

- Las visitas a sitios maliciosos se hacen en contenedores efímeros y endurecidos, que solo llegan a IPs públicas (cortafuegos del sandbox con iptables, fail-closed).
- Salida opcional por un VPS propio con WireGuard; si el túnel cae, la ejecución falla y nunca sale por la IP del servidor. Configuración del VPS cifrada en la base de datos.
- Nada contacta con un objetivo desde la IP del servidor sin permiso expreso: confirmación en cada acción manual y permiso explícito para las automáticas.

### Takedown e inteligencia

- Vías de takedown ordenadas según la naturaleza del activo (registrador, hosting, CDN, DNS, registro del TLD, plataforma y listas de bloqueo), con sus canales de abuso.
- Catálogo de proveedores con reglas de reconocimiento; los descubiertos se añaden con un clic.
- IOCs propuestos por las herramientas y aceptados por el analista, con TLP, confianza y etiquetas; exportación a CSV, STIX 2.1 (OpenCTI) y MISP, solo de los compartibles y con TLP que lo permita.

### Usuarios

- Usuarios locales con roles (lector, analista, admin, master) y permisos adicionales; contraseñas argon2id, bloqueo por intentos fallidos y sesiones con caducidad.
- Visibilidad por cliente para lectores y analistas; lo que no se ve responde 404.
- Registro de auditoría de todas las acciones que modifican algo, los inicios de sesión y las descargas sensibles.
- Página propia de Usuarios y Auditoría en el menú de la cabecera.

### Despliegue

- Modo de producción (`docker-compose.prod.yml`): la UI compilada servida por nginx sin privilegios (con cabeceras de seguridad y caché de ficheros estáticos), backend sin recarga y con varios procesos, reinicio automático y solo la web publicada, en `127.0.0.1` por defecto.
- Postgres y Redis escuchan solo en la propia máquina; en producción, ni eso.
- La auditoría registra la IP real del cliente detrás del proxy inverso.
- Documentación de copias de seguridad, restauración, actualización y vuelta a la versión anterior.
- Licencia doble MIT o Apache-2.0 y política de seguridad ([SECURITY.md](SECURITY.md)) con reporte privado de vulnerabilidades.

### Corregido

- El planificador ya no se bloquea cuando hay muchas periódicas vencidas que no se pueden lanzar (herramienta inactiva, sin permiso…): se vuelven a mirar como mucho una hora después y dejan sitio al resto.
- El cambio de estado en masa ya no se corta con un error 500 si falla un activo: sigue con el resto e informa de cuáles fallaron (y si el estado llegó a cambiar).
- Los textos de la interfaz muestran los días de inactividad configurados en lugar de «30 días» fijos.
- El indicador de estado de la API, PostgreSQL y Redis se muestra solo en Configuración.

[Sin publicar]: https://github.com/jodarb/TakedownHQ/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/jodarb/TakedownHQ/releases/tag/v1.0.0
