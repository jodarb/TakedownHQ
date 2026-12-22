# Changelog

Cambios de cada versión de TakedownHQ. El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y las versiones, [Versionado Semántico](https://semver.org/lang/es/).

Cada versión indica en **Al actualizar** lo que haya que hacer a mano. El procedimiento general está en [docs/INSTALACION.md](docs/INSTALACION.md#actualización).

## [Sin publicar]

Primera versión, aún en desarrollo.

### Al actualizar (desde una instalación anterior)

- **Haz una copia de la base de datos antes de actualizar.** La migración `0033` convierte cada solicitud de takedown en un caso propio (con su cronología y sus evidencias) y no se puede deshacer. La `0035` deja cada caso con un solo estado: los borradores pasan a «Pendiente de enviar»; los enviados, con acuse o sin respuesta, a «Enviado»; los resueltos (y los cerrados de un activo retirado), a «Resuelto con éxito», y los rechazados y el resto de cerrados, a «Resuelto sin éxito». El motivo del cierre pasa a una nota del caso.
- **Rotación de user agents** (migraciones `0037` y `0038`): reconstruye la imagen de captura y el lanzador (`docker compose up -d --build capture-runner capture-launcher`) y reinicia `worker` y `beat`. Hasta entonces, las capturas se hacen con un solo user agent. El lanzador admite `CAPTURE_UA_TIMEOUT` (60 s por cada user agent tras el primero).
- **Reglas del ciclo de vida:** la migración `0034` convierte en reglas editables los cambios de estado que antes estaban en el código: «Vuelve tras retirada» (aplica) y «Posible caída» (aplica si tenías «Cambiar el estado automáticamente» = 1 en «¿Sigue en línea?»; si no, sugiere). Ese parámetro desaparece. Reinicia `worker` y `beat` para cargar las tareas nuevas.
- **Puertos en `.env`: solo el número.** Postgres y Redis se publican ya siempre en `127.0.0.1`, y la web de producción en `FRONTEND_BIND` (`127.0.0.1` por defecto). Si tenías `127.0.0.1:5432` o similar en `FRONTEND_PORT`, `POSTGRES_EXPOSE_PORT` o `REDIS_EXPOSE_PORT`, deja solo el puerto.
- **En un servidor, pasa al modo de producción:** añade `COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml` a `.env`, y comprueba que `POSTGRES_PASSWORD` está definida (es obligatoria en producción).
- **Usuario inicial `admin` / `admin`.** En una instalación nueva sin `MASTER_PASSWORD`, el master inicial es `admin` con la contraseña `admin` (antes, `master` con una contraseña generada). Las instalaciones que ya tienen un master no cambian. Si tu `.env` copia el ejemplo antiguo, `MASTER_USERNAME=master` se mantiene.
- **Reputación, acortadores, Wayback Machine y dominios parecidos** (migración `0040`): reinicia `worker` y `beat` tras actualizar. Para las fuentes de «Reputación» con clave, añade a `.env` las que tengas: `URLHAUS_AUTH_KEY`, `GOOGLE_SAFE_BROWSING_KEY`, `VIRUSTOTAL_API_KEY` y, opcionales, `URLSCAN_API_KEY`, `ARCHIVE_ORG_ACCESS_KEY` y `ARCHIVE_ORG_SECRET_KEY` (ver `.env.example`). También se pueden guardar desde la web (ver «Herramientas»), y para eso hace falta `SECRETS_ENCRYPTION_KEY`. Sin ellas, esas fuentes no se consultan (ni salen en el resultado) y el resto funciona. «Wayback Machine» se lanza por defecto al pasar a «Confirmado» y lo que guarda queda público en archive.org: si no lo quieres, quita el disparador en Configuración → Herramientas.
- **Catálogo de proveedores ampliado** (migración `0042`, se aplica sola al reiniciar el backend): añade los proveedores precargados que no tengas y, en los que ya tienes (mismo nombre o mismo IANA ID, ASN, sufijo de host o TLD), solo las reglas, tipos y canales que les falten; su nombre, notas, canal preferido y estado no cambian. Si borraste a propósito algún proveedor precargado, volverá a aparecer: bórralo o desactívalo de nuevo en Proveedores. Se aplica una sola vez.
- **Proxy inverso:** ya no hace falta `proxy_set_header Host localhost` ni las cabeceras de WebSocket. Usa `proxy_set_header X-Forwarded-For $remote_addr;` para que la auditoría registre la IP real (ejemplo en [docs/INSTALACION.md](docs/INSTALACION.md#4-acceso-a-la-web)).

### Activos y ciclo de vida

- **Clientes con créditos** (Configuración → Créditos, solo admins; desactivado por defecto): cada cliente puede tener una bolsa fija de créditos o una renovación periódica (mensual, trimestral o anual, con o sin acumular lo que sobra). Cada activo dado de alta para el cliente consume uno, salvo los marcados «No consume crédito» en su detalle (o en masa). Una configuración general se aplica a todos los clientes (o a los que no tienen, y opcionalmente a los nuevos) y luego se ajusta cada uno. Todos los usuarios ven junto a cada cliente los créditos consumidos y los que quedan; sin créditos se avisa en rojo, pero los activos se registran igual. Migración `0039`.
- **Alta con valores defanged más completa:** al dar de alta un dominio o una URL (y al marcar IOCs o añadir dominios legítimos) se aceptan más formas de defang, que se guardan sin él: `hxxps[:]//`, `h**ps://`, `[https]://`, `https:[//]`, `fxp://`, `{.}`, `[ . ]`, `(dot)`, `\.`, `ejemplo[.com`, `[/]`, `(at)` y los caracteres invisibles que se cuelan al copiar de informes.
- **Exportar la lista de activos a CSV**, con los filtros y el orden actuales y con las columnas visibles o con todas. Queda en la auditoría.
- **Columnas de la lista de activos a elegir** (Configuración → General → «Lista de activos»): un admin decide qué columnas se ven y en qué orden, para todos los usuarios.
- **Ticket, «Solicitado» y «Retirado» en el activo**, editables en «Dato del estado» y como columnas de la lista (visibles por defecto, ordenables; el ticket entra en la búsqueda). «Solicitado» se rellena sola con el primer caso y «Retirado» al pasar a «Retirado», si no se pusieron a mano. Al actualizar, la migración `0036` las rellena en los activos que ya tenían casos o una retirada.
- **Reglas del ciclo de vida** (Configuración → Ciclo de vida): el administrador decide qué cambios de estado se sugieren o se aplican solos. Cada regla tiene estados de origen y destino, condiciones sobre las comprobaciones de «¿Sigue en línea?» (resultado, respuesta y código HTTP, DNS, suspensión en el registro, página de suspendido), N comprobaciones seguidas, la comprobación anterior («pasa de 2xx a 4xx») y el tiempo mínimo en el estado. Ninguna regla está fija en el código, tampoco la de reactivación.
- Alta de dominios y URLs, con normalización y valores *defanged* (`hxxps://ejemplo[.]com`). Alta rápida desde la barra lateral.
- Clientes, naturaleza del activo (registro malicioso, sitio comprometido, abuso de plataforma) y ciclo de vida: detectado → confirmado → solicitado → retirado, con las ramas rechazado, reactivado y descartado.
- Historial de estado, cliente y naturaleza con hora UTC y autor. ID visible incremental e inmutable (`#12`), garantizado en la base de datos.
- Lista virtualizada con filtros en la URL (el de estado admite varios a la vez, también al exportar), orden en el servidor por cualquier columna y acciones en masa: estado, cliente, naturaleza, notas, evidencias, apagar o reanudar periódicas y borrado con confirmación escrita.
- Evidencias con SHA-256, que se descargan siempre como adjunto y nunca se abren en el navegador.
- Ficha del activo: el estado se cambia pulsando el diagrama del ciclo de vida (una flecha animada muestra el cambio y una ventana pide confirmarlo, con nota opcional), con el historial de estados al lado. «Detalles» en tres bloques: dato del artefacto, dato del estado y dato del proveedor (plataforma, registrador, registro del TLD y hosting). El dominio de una URL o de un subdominio se muestra en árbol, con un «+» para dar de alta cada nivel.

### Herramientas

- WHOIS (RDAP) con registrador, contacto de abuso y operador del registro del TLD; registros DNS; hosting (IP, ASN, red, país, CDN y abuso); subdominios por Certificate Transparency.
- Webs y capturas: captura de pantalla, redirecciones, detección de cambios entre visitas, análisis de phishing (datos que pide, adónde los envía, indicadores de kit) y certificado TLS con dominios hermanos.
- **Rotación de user agents en las capturas:** cada web se visita como escritorio, iPhone, Android y Googlebot (y con los user agents que se añadan en Configuración → General). Si alguno ve un contenido distinto (otra URL final, otro código, otro texto, formularios que piden otros datos…), se guarda aparte con su captura, su análisis de phishing y lo que cambia; así se ven los kits que solo se enseñan a móviles o se esconden a los buscadores. Sus hallazgos entran en «IOCs propuestos» y en los indicios de phishing. Las capturas tardan más (una visita por user agent).
- **«¿Sigue en línea?» prueba también los móviles:** si el escritorio no ve la web, prueba los demás user agents hasta que uno la ve; basta con uno para que siga en línea, y el motivo dice con cuál.
- **Todos los user agents o solo el principal:** cada herramienta lo tiene en su configuración (para disparadores y periódicas) y el analista lo elige al ejecutarla a mano en el activo y al capturar una ruta descubierta.
- «¿Sigue en línea?» (DNS, estado RDAP y web), con sugerencia de «Retirado» y paso automático a «Reactivado» cuando un activo retirado vuelve.
- Descubrimiento de rutas con diccionario editable y captura bajo demanda de cada ruta.
- Contenido descargable en URLs: tipo real por firma, hashes y guardado como evidencia sin abrirlo (con soporte de Google Drive y Dropbox).
- Disparadores al registrar y al cambiar de estado, una vez o periódicos; periódicas por activo con prioridad del ajuste del activo y apagado por cierre o por inactividad.
- Lista común de dominios legítimos que las herramientas no tratan como sospechosos.
- **Reputación** («¿ya está marcado?»), en dominios y URLs: si ya aparece como malicioso en OpenPhish, URLhaus, Google Safe Browsing, VirusTotal o urlscan.io, con su veredicto y desde cuándo, en «Detalles». No toca al objetivo. Se lanza al registrar y cada día desde que pasa a «Solicitado», para ver cuándo lo incluyen. Las fuentes que necesitan clave se desactivan si falta.
- **Expansión de acortadores** en URLs, sin salir a la red: si la URL es de un acortador (bit.ly, t.co, cutt.ly…; lista editable en Configuración → Herramientas), su destino final sale de la última captura y se da de alta como activo con un botón.
- **Wayback Machine** en dominios y URLs: guarda la página en archive.org («Save Page Now»; quien la visita es archive.org) y deja el enlace a la copia con su fecha como evidencia externa, con la fecha del primer archivado para fechar la campaña. Por defecto, al pasar a «Confirmado». En «Detalles» dice solo «Sí» (con las copias en un desplegable, con su fecha y su código) o «No», y solo cuenta las copias que muestran la página (guardadas con 2xx; no las de 404, 403 o redirecciones); si no se puede guardar, la ejecución dice por qué (la web no resuelve, bloquea a archive.org, 404…) y no se reintenta en balde.
- **Dominios parecidos** (typosquatting): en la ficha de cada cliente (icono junto a su nombre en la barra lateral) se guardan sus dominios oficiales y se comprueban a mano sus variantes (letras cambiadas, homoglifos e IDN, guiones, palabras añadidas, otros TLD…) por DNS y RDAP, con lo registrado, lo que resuelve o tiene correo, lo nuevo o cambiado desde la comprobación anterior y un botón para darlas de alta como activo. No visita ninguna web.
- **Claves de API desde la web:** un admin guarda las claves de «Reputación» y «Wayback Machine» en la tarjeta de cada herramienta (Configuración → Herramientas). Se guardan cifradas, no se vuelven a mostrar y sustituyen a las del `.env`; la tarjeta dice de dónde sale cada una (web, `.env` o ninguna). Migración `0041`.
- Detección de plataforma en URLs y dominios, sin salir a la red: con el catálogo de proveedores o una lista integrada de plataformas conocidas (Google Drive, Firebase, GitHub Pages, Netlify, Telegram…).

### Seguridad operativa

- Las visitas a sitios maliciosos se hacen en contenedores efímeros y endurecidos, que solo llegan a IPs públicas (cortafuegos del sandbox con iptables, fail-closed).
- Salida opcional por un VPS propio con WireGuard; si el túnel cae, la ejecución falla y nunca sale por la IP del servidor. Configuración del VPS cifrada en la base de datos.
- Dos métodos de salida más, además de WireGuard: **SSH** (un túnel a tu VPS con una clave, sin instalar nada en él; solo se conecta si el servidor presenta la clave indicada) y **SOCKS5** (un proxy propio o de un proveedor, con usuario y contraseña opcionales; no cifra entre el servidor y el proxy). Configuración → VPS de salida explica los pros y contras de cada uno y, debajo, una sección «Cómo funciona la salida por el VPS» con diagramas: una descripción general y una pestaña por método con quién ve qué, cómo prepararlo y qué revisar si falla. Si la salida no está disponible, «Probar conexión» dice la causa.
- Nada contacta con un objetivo desde la IP del servidor sin permiso expreso: confirmación en cada acción manual y permiso explícito para las automáticas.
- Configuración → General → «Permitir salir por la IP del servidor»: desactivado, las herramientas que tocan al objetivo solo pueden salir por el VPS; sin él no se ejecutan de ninguna forma (ni a mano, ni por disparador, ni periódicas, ni las que ya estaban en cola).

### Takedown e inteligencia

- Vías de takedown ordenadas según la naturaleza del activo (registrador, hosting, CDN, DNS, registro del TLD, plataforma y listas de bloqueo), con sus canales de abuso. Si el activo está en una plataforma, su vía va la primera, y nunca se propone registrar como activo el dominio de una plataforma conocida.
- Casos de takedown: cada caso es una petición de retirada a una vía (canal, texto, referencia del proveedor y estado: pendiente de enviar, enviado, resuelto con éxito o resuelto sin éxito, que se cambia desde la propia fila del caso), con su correo enviado, sus evidencias y su cronología. Un activo puede tener varios casos abiertos a la vez para pedir la retirada a varias vías en paralelo. El envío es manual y la app lo registra. Pestaña «Casos» con filtros, y caja «Takedown» en la ficha del activo: los casos abiertos arriba, debajo todas las vías (cada una con sus casos, «Abrir caso» y, si su proveedor no está en el catálogo, «Añadir al catálogo»), y plegados los casos resueltos, los proveedores por completar en el catálogo y los ficheros del activo sin caso.
- Al abrir un caso, el canal se rellena con el que ya conoce la vía (p. ej. el buzón de abuso del registrador). Arrastrando el correo ya enviado (`.eml`) se rellenan destinatarios, asunto, texto y fecha, se elige la vía por el destinatario, el caso queda registrado como enviado y el correo se guarda en él. Las evidencias se anexan aparte, a cada caso.
- El caso sugiere pasar el activo a «Solicitado» al enviar la primera solicitud, y al cerrar el activo se pregunta si resolver también sus casos abiertos (con éxito si se ha retirado; sin éxito si se descarta).
- Las listas de bloqueo en las que «Reputación» ya ve el activo (Google Safe Browsing, Netcraft… también si lo marca su motor en VirusTotal) no se proponen en las vías: salen como «ya incluido» con la fecha.
- Catálogo de proveedores con reglas de reconocimiento; los descubiertos se añaden con un clic.
- **Catálogo precargado ampliado** a 184 proveedores con sus canales de abuso: registradores (también los españoles: DonDominio, Dinahosting, Arsys, cdmon, acens, Nominalia…), hostings y CDN por ASN, plataformas de alojamiento, formularios y ficheros (Netlify, Vercel, Wix, Typeform, Dropbox, MEGA…), redes sociales, correo, marketplaces, registros de TLD (con INCIBE-CERT para `.es`) y más listas de bloqueo (PhishTank, Spamhaus, ESET, Norton, FortiGuard, Cisco Talos…). Los proveedores que ya tengas no se duplican ni se pisan: solo se completan sus reglas y canales. Migración `0042`.
- IOCs propuestos por las herramientas (botón «IOCs» en la cabecera del activo, que abre en una ventana los IOCs marcados y los propuestos) y aceptados por el analista, con TLP, confianza y etiquetas; exportación a CSV, STIX 2.1 (OpenCTI) y MISP, solo de los compartibles y con TLP que lo permita.

### Usuarios

- Usuarios locales con roles (lector, analista, admin, master) y permisos adicionales; contraseñas argon2id, bloqueo por intentos fallidos y sesiones con caducidad.
- Visibilidad por cliente para lectores y analistas; lo que no se ve responde 404.
- Usuario inicial `admin` / `admin`, con un aviso en la cabecera mientras no se cambie la contraseña.
- Auditoría con página propia (solo admins y masters) y cuatro registros: actividad, administración, usuarios y acceso (cada petición a la API, como el `access.log` de Apache). Filtros por periodo, usuario, IP, texto, acción, resultado, método y código. «Descargar registros» baja cualquiera de ellos, o los cuatro en un ZIP, entero o en un rango de fechas. El registro de acceso se guarda 30 días por defecto (configurable).
- Página propia de Usuarios y Auditoría en el menú de la cabecera.

### Interfaz

- Estética común con IntelChecker: paleta pizarra azulada con primario azul, nombre a dos tonos con el lema, menú secundario a la derecha de la cabecera y las áreas de trabajo (Activos, Casos, Proveedores, IOCs) como pestañas debajo.
- **Logo de tu empresa en la cabecera** (opcional): `logo-light.png` y `logo-dark.png` en la raíz del repositorio, uno por tema (con uno solo, sirve para los dos), a la derecha de la marca. Se incluye al compilar: tras añadirlo o cambiarlo, `docker compose up -d --build frontend` ([docs/INSTALACION.md](docs/INSTALACION.md#logo-de-la-empresa)).
- El «Registro de cambios por herramientas» del activo sale plegado, con el número de cambios y la fecha del último; se despliega pulsando en la cabecera.

### Despliegue

- Modo de producción (`docker-compose.prod.yml`): la UI compilada servida por nginx sin privilegios (con cabeceras de seguridad y caché de ficheros estáticos), backend sin recarga y con varios procesos, reinicio automático y solo la web publicada, en `127.0.0.1` por defecto.
- Postgres y Redis escuchan solo en la propia máquina; en producción, ni eso.
- La auditoría registra la IP real del cliente detrás del proxy inverso.
- Documentación de copias de seguridad, restauración, actualización y vuelta a la versión anterior.
- README con capturas (hechas con datos ficticios); instalación y operación en [docs/INSTALACION.md](docs/INSTALACION.md).
- Licencia doble MIT o Apache-2.0 y política de seguridad ([SECURITY.md](SECURITY.md)) con reporte privado de vulnerabilidades.

### Corregido

- El planificador ya no se bloquea cuando hay muchas periódicas vencidas que no se pueden lanzar (herramienta inactiva, sin permiso…): se vuelven a mirar como mucho una hora después y dejan sitio al resto.
- El cambio de estado en masa ya no se corta con un error 500 si falla un activo: sigue con el resto e informa de cuáles fallaron (y si el estado llegó a cambiar).
- Los textos de la interfaz muestran los días de inactividad configurados en lugar de «30 días» fijos.
- El indicador de estado de la API, PostgreSQL y Redis se muestra solo en Configuración.

[Sin publicar]: https://github.com/jodarb/TakedownHQ/commits/main
