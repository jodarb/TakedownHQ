# Plan de trabajo

Este documento tiene dos partes:

1. **Plan en curso** (desde el 2026-12-10): casos de takedown, herramientas para URLs y lo que queda del plan de herramientas. Es el que se sigue ahora, etapa a etapa.
2. **Plan original de herramientas e IOCs** (2026-10-08), más abajo: el diseño de cada fase y lo que se hizo. Las etapas del plan en curso remiten a él donde hace falta.

Lo que no entra en el plan en curso (errores abiertos, tests, alta masiva, usuarios…) está en [todo.md](../todo.md).

---

# 1 · Plan en curso (desde el 2026-12-10)

**Cómo seguirlo.** Las etapas van en orden. Al terminar un punto, márcalo con `[x]` y la fecha. Si algo se decide distinto sobre la marcha, anótalo en «Decisiones» o en el propio punto. Cada etapa se cierra con estas 4 tareas:

- actualizar CLAUDE.md, [HERRAMIENTAS.md](HERRAMIENTAS.md), [API.md](API.md) y [MODELO-DATOS.md](MODELO-DATOS.md) si aplica;
- añadir una entrada en el CHANGELOG, en «[Sin publicar]»;
- añadir los tests;
- pasar Ruff, pytest, `tsc` y oxlint.

Tamaños: **S** = un día o menos, **M** = de 2 a 4 días, **L** = una semana o más.

## Decisiones (2026-12-10)

- **Un caso por activo**, de momento. *Cambiado el 2026-12-21: un caso es una petición a una vía, y un activo tiene varios, abiertos a la vez si se pide a varias vías en paralelo (migraciones `0031` y `0033`); las solicitudes ya no existen aparte y las evidencias son de cada caso. Cada caso tiene un solo estado: pendiente de enviar, enviado, resuelto con éxito o resuelto sin éxito (migración `0035`). Ver CLAUDE.md, «Casos de takedown».* El modelo deja un caso con un único activo. Pasar a varios activos por caso queda para más adelante, y conviene que la migración no lo impida.
- **Envío manual** de las solicitudes. La app prepara el texto, lo deja listo para copiar o abrir en el cliente de correo o en el formulario web, y el analista lo marca como enviado. Sin SMTP por ahora.
- **Claves de API: solo las fuentes gratuitas básicas.**
  - Sin clave: OpenPhish (feed de la comunidad) y crt.sh.
  - Con clave gratuita: URLhaus (Auth-Key de abuse.ch), Google Safe Browsing, VirusTotal (API pública) y urlscan.io.
  - Quedan fuera:
    - las de pago (SecurityTrails, Validin, relaciones de VirusTotal), anotadas en todo.md;
    - PhishTank, porque no admite registros nuevos de clave;
    - Netcraft, porque no tiene API pública de consulta.
  - **Ojo:** las condiciones gratuitas de Google Safe Browsing y de VirusTotal son para uso no comercial. Para un uso comercial, Google ofrece Web Risk. Revisarlo antes de producción.
- **Sin periódicas por cliente.** La comprobación de dominios parecidos se lanza **a mano** desde la ficha del cliente. Las periódicas siguen siendo solo por activo.

## Etapa 0 · Detección de plataforma · S

- [x] **0.1 Herramienta `platform`** («Detección de plataforma»), solo para URLs y sin red · hecho el 2026-12-10
  - Se lanza al registrar (una vez) y también a mano.
  - Compara el host de la URL con dos fuentes, en este orden:
    1. los `host_suffixes` de los proveedores activos del catálogo;
    2. si ninguno coincide, una lista integrada de plataformas conocidas (`KNOWN_PLATFORMS` en `tools/platforms.py`: Google Drive, Firebase, GitHub Pages, Netlify, Telegram…).
  - **El catálogo manda** para que el nombre de la plataforma coincida con el proveedor que usan las vías. Dentro de cada fuente gana el sufijo más largo: `sites.google.com` antes que `google.com`.
  - Rellena «Plataforma» solo si está vacía: nunca pisa lo que haya puesto el analista. Si ya tiene una y detecta otra, lo dice en la salida.
  - El worker le pasa el catálogo en `params["platform_catalog"]`, igual que con los dominios legítimos.
- [x] **0.2 Motor de vías** · hecho el 2026-12-10
  - En URLs, si la URL tiene «Plataforma» o su host es de una plataforma conocida que no está en el catálogo, sale la vía de plataforma con su propuesta de alta.
  - Antes, solo salía si la plataforma estaba en el catálogo: una URL de drive.google.com solo proponía registrar google.com como activo.
  - La propuesta lleva el sufijo de la plataforma (`drive.google.com`) en vez del dominio registrado (`google.com`).
  - En una plataforma conocida ya no se propone registrar su dominio.
- [x] **0.3 Cierre:** tests (`tests/test_platform.py`), documentación y CHANGELOG · hecho el 2026-12-10
- [ ] **0.4 (opcional) Volver a ejecutarla al cambiar el catálogo:** al guardar un proveedor con `host_suffixes`, lanzarla sobre los activos URL sin plataforma cuyo host coincida. Hoy hay que relanzarla a mano.

> El motor de vías ya reconocía la plataforma por el host al consultarse (`Catalog.by_host`). Lo que aporta esta etapa es rellenar el campo «Plataforma» (se ve, se filtra y se busca en la lista), reconocer las plataformas que todavía no están en el catálogo y proponer su alta con la regla correcta.

## Etapa 1 · Casos de takedown (fase 4) · L

Hoy el seguimiento se hace solo con el estado del activo. Un **caso** reúne las **solicitudes** enviadas a cada vía para retirar un activo.

- [x] **1a. Modelo y registro manual · M** · hecho el 2026-12-10
  - **Cómo quedó** (detalle en CLAUDE.md → «Casos de takedown»):
    - Un caso por activo, con `asset_id` único. Se cierra y se reabre en lugar de crear otro.
    - La API va bajo `/assets/{id}/case`, más `GET /cases`, en vez de `/cases/{id}`, para que la visibilidad por cliente salga del activo.
    - El permiso es `asset.write`.
    - Solo se borran los borradores.
    - En el cambio de estado en masa no se pregunta si cerrar los casos.
  - **Diseño original:**
  - **Tabla `takedown_cases`:**
    - `asset_id`, con un solo caso abierto por activo;
    - estado (`open` | `closed`), motivo del cierre, notas;
    - `opened_at`, `closed_at` y autor.
  - **Tabla `takedown_requests`**, una fila por solicitud a una vía:
    - caso;
    - `provider_id`, que puede ser nulo;
    - una copia de la vía tal como estaba (tipo, nombre y motivo), porque el motor de vías no guarda nada;
    - el canal usado (`email` | `form` | `phone` | `web` y su valor);
    - el asunto y el cuerpo enviados;
    - las evidencias adjuntas (IDs);
    - la referencia o ticket del proveedor;
    - el estado: `draft` → `sent` → `acknowledged` → `resolved`, o `rejected`, o `no_response`;
    - `sent_at` y `last_activity_at`.
  - **Tabla `takedown_request_events`:** la cronología de cada solicitud (enviada, respuesta, recordatorio, nota, cambio de estado), con su autor.
  - **API:**
    - `GET`/`POST /assets/{id}/case`;
    - `POST /cases/{id}/requests`;
    - `PATCH /requests/{id}`;
    - `POST /requests/{id}/events`;
    - `GET /cases` (lista con filtros).
  - **Interfaz:**
    - Pestaña **«Casos»** junto a Activos, Proveedores e IOCs.
    - En el detalle del activo, una caja «Caso» con sus solicitudes.
    - Botón **«Crear solicitud»** en cada vía de `TakedownRoutesCard`.
  - **Relación con el estado del activo:** solo se proponen cambios, nunca se aplican solos.
    - Al marcar enviada la primera solicitud, se propone pasar el activo a «Solicitado».
    - Si una solicitud se marca resuelta y «¿Sigue en línea?» lo da por caído, se propone «Retirado».
    - Al cerrar el activo (Retirado o Descartado), se pregunta si cerrar el caso.
  - **Permisos:** el analista crea y gestiona; el lector solo ve. Todo pasa por la auditoría y la visibilidad por cliente.
- [ ] **1b. Plantillas por proveedor · M**
  - **Tabla `request_templates`:** nombre, idioma (`es` | `en`), asunto y cuerpo.
    - Cada plantilla es de un proveedor concreto (`provider_id`) o genérica por tipo de vía (`route_kind`: registrador, hosting, CDN, plataforma, DNS, lista de bloqueo…).
    - Se usa la del proveedor si existe y, si no, la genérica.
  - **Variables:** activo (valor *defanged* y sin *defang*), tipo, cliente, naturaleza, WHOIS (registrador, fecha de creación), IPs, ASN y hosting, URL final, evidencias (nombre y SHA-256), IOCs del activo, fecha y firma.
  - **Plantillas:** se rellenan con Jinja2 en `SandboxedEnvironment` y hay vista previa antes de crear la solicitud.
  - **Semilla en la migración:** una plantilla genérica por tipo de vía, en español y en inglés.
  - **Edición:** en Configuración → «Plantillas», con la plantilla del proveedor accesible también desde su ficha.
- [ ] **1c. Envío manual · S**
  - **Emails:** «Copiar asunto», «Copiar cuerpo» y un enlace `mailto:` con el asunto y el cuerpo. Si es muy largo, solo el asunto y aviso de pegar el cuerpo.
  - **Formularios web:** abrir el formulario en una pestaña nueva con el texto listo para copiar.
  - **Evidencias:** botón para descargar las adjuntas.
  - **«Marcar como enviada»:** guarda la fecha y, si se da, la referencia del proveedor.
  - **Adelantado (2026-12-10):** canal en un solo desplegable (automáticos de la vía / manuales) y lectura del correo ya enviado (`.eml`) para rellenar la solicitud (`POST /assets/{id}/case/parse-email`).
- [ ] **1d. Seguimiento y tiempos de respuesta · M**
  - **Recordatorios:** una tarea de Beat marca «sin respuesta» las solicitudes enviadas sin actividad en N días, configurables en Configuración → General (7 por defecto). Se ven en la lista de casos y en la columna «Aviso» de la lista de activos.
  - **Tiempos por proveedor:** mediana del envío a la primera respuesta y del envío a «Retirado», con el número de solicitudes. Se muestran en la ficha del proveedor y junto a la vía en `TakedownRoutesCard`.

## Etapa 2 · Herramientas para URLs

- [x] **2.1 Reputación (`reputation`) · M** (es el bloque 4.1 del plan original) · hecho el 2026-12-22
  - **Cómo quedó** (detalle en CLAUDE.md → `reputation`): URLhaus también pide clave (Auth-Key gratuita de abuse.ch). Los disparadores por defecto son al registrar y, al pasar a «Solicitado», cada 24 h; el de «al enviar una solicitud a una lista de bloqueo» no está (los casos no lanzan herramientas). Las listas de bloqueo ya incluidas se reconocen también por los motores de VirusTotal que lo marcan. Citar la ejecución en las solicitudes queda para las plantillas (1b).
  - **Fuentes:**
    - OpenPhish: el feed de la comunidad se descarga y se guarda en caché unas horas, no se consulta por activo.
    - URLhaus.
    - Google Safe Browsing (Lookup API v4).
    - VirusTotal: informe de la URL y del dominio, respetando el límite de la API pública (4 consultas por minuto).
    - urlscan.io: búsqueda de escaneos públicos.
  - **Sin clave:** cada fuente con clave queda desactivada con un aviso si falta su clave en `.env`, y la herramienta funciona con las demás.
  - **Aplica a** dominios y URLs. Nunca toca el objetivo: solo consulta servicios de terceros desde el worker.
  - **Resultado:** en qué listas está, con su veredicto y desde cuándo. Se guarda en una propiedad nueva del activo, `reputation`, y la ejecución sirve como evidencia que se puede citar en las solicitudes.
  - **Motor de vías:** las listas de bloqueo del catálogo donde ya aparece se marcan como «ya incluida» y no se proponen.
  - **Disparadores:** al registrar, y al enviar una solicitud a una lista de bloqueo (enlaza con la etapa 1), con una periódica diaria para saber cuándo la incluyen.
- [x] **2.2 Expansión de acortadores · S** · hecho el 2026-12-22 (`shortener`; la lista va en `tool_wordlists` y la propuesta de alta, en «Detalles» de la URL)
  - **Lista editable** de acortadores (bit.ly, t.co, cutt.ly, tinyurl…), guardada en `tool_wordlists`.
  - **Sin red:** usa la cadena de redirecciones de la última captura de la URL. Si no hay captura, propone lanzar «Webs y capturas».
  - **Resultado:** muestra el destino final y propone darlo de alta como activo URL, con un botón. No lo da de alta sola.
- [x] **2.3 Wayback Machine · S–M** · hecho el 2026-12-22 (`wayback`; por defecto al pasar a «Confirmado». El enlace a la copia está en «Detalles» y en la ejecución, no como fichero de evidencia)
  - **«Save Page Now»:** guarda la URL en archive.org, que es quien la visita, no tu servidor. El enlace al archivo queda como evidencia externa con fecha.
  - **Consulta CDX:** fecha del primer archivado, que sirve para fechar la campaña.
  - **Ritmo:** la herramienta es solo manual, o se lanza al pasar a «Confirmado», con reintentos porque «Save Page Now» limita las peticiones.
- [ ] **2.4 Pivote en urlscan.io · M**
  - **Búsqueda:** escaneos públicos con la misma ruta o el mismo hash de página en otros dominios, es decir, el mismo kit.
  - **Resultado:** propone esos dominios o URLs como activos relacionados.
  - **Diseño:** es el primer «proveedor conectable» de la etapa 4.2, así que se diseña ya con esa interfaz.

## Etapa 3 · Lo que queda del análisis del phishing (bloque 3.1 del plan original)

- [ ] **3.1 HTML y registro de red de la captura como evidencia,** con su hash · S
- [ ] **3.2 Destinos de los datos** (Telegram, Discord, Firebase…) propuestos como activos o vías, con su plataforma del catálogo · S–M
- [ ] **3.3 Datos de marca por cliente:** dominios oficiales y palabras de marca, en la ficha del cliente · S. Lo necesitan la 3.4 y la 4.1.
  - **Dominios oficiales: hechos el 2026-12-22** con la 4.1 (`clients.official_domains`, ficha del cliente `/clients/:id`). Faltan las palabras de marca (las necesita la 3.4).
- [ ] **3.4 Marca suplantada · M**
  - Compara el título, los textos y el favicon de la captura con los datos de marca de los clientes.
  - Si el activo no tiene cliente, lo propone.
- [ ] **3.5 Envío de prueba con datos ficticios** · M. Opcional, desactivado por defecto y lo último, porque es lo más intrusivo.

## Etapa 4 · Dominios parecidos e infraestructura relacionada

- [x] **4.1 Dominios parecidos (typosquatting, fase 6 del plan original) · M** · hecho el 2026-12-22
  - **Cómo quedó** (detalle en CLAUDE.md → «Dominios parecidos»): generador propio sin dependencias (no dnstwist). Se guardan todas las variantes, también las no registradas, en `watched_variants`, y cada comprobación en `variant_scans`. RDAP solo de las registradas sin fecha, hasta 40 por comprobación.
  - **Variantes:** se generan a partir de los dominios de marca del cliente (de la etapa 3.3): omisión, repetición, transposición, sustitución, homoglifos/IDN, cambio de TLD, guiones y palabras añadidas. Evaluar dnstwist como librería; su licencia es Apache-2.0.
  - **Comprobación:** DNS (A, MX, NS) y RDAP para cada variante. **Se lanza a mano** desde la ficha del cliente: sin periódicas por cliente (ver «Decisiones»).
  - **Tabla `watched_variants`:** cliente, variante, si está registrada, si resuelve, si tiene MX, fecha de alta y última comprobación.
  - **Página por cliente:** variantes vigiladas, lo nuevo o cambiado desde la última comprobación y un botón para darlas de alta como activo.
- [ ] **4.2 Infraestructura relacionada (fase 7 del plan original), solo con fuentes gratuitas · M**
  - **Proveedores conectables:** se usa el que tenga clave configurada.
  - **Fuentes:**
    - pivote por certificado (SAN y número de serie) en crt.sh;
    - urlscan.io (de la etapa 2.4);
    - IP inversa con una fuente gratuita, a elegir en ese momento, con un aviso en CDN y hosting compartido.
  - **Resultado:** propuestas de activos o IOCs con la relación indicada: «misma IP», «mismo certificado» o «mismo NS».

## Orden

| # | Punto | Tamaño | Estado |
|---|---|---|---|
| 1 | 0 · Detección de plataforma | S | ✅ 2026-12-10 (falta la 0.4, opcional) |
| 2 | 1a–1d · Casos | L | 1a ✅ 2026-12-10; sigue 1b |
| 3 | 2.1 · Reputación | M | ✅ 2026-12-22 |
| 4 | 2.2 · Acortadores | S | ✅ 2026-12-22 |
| 5 | 2.3 · Wayback Machine | S–M | ✅ 2026-12-22 |
| 6 | 3.1–3.2 · Evidencias HTML/HAR y destinos | S + S–M | — |
| 7 | 3.3–3.4 · Marca del cliente y marca suplantada | S + M | 3.3: dominios oficiales ✅ 2026-12-22 (faltan las palabras de marca) |
| 8 | 4.1 · Dominios parecidos | M | ✅ 2026-12-22 |
| 9 | 2.4 + 4.2 · urlscan.io e infraestructura relacionada | M + M | — |
| 10 | 3.5 · Envío de prueba (opcional) | M | — |

---

# 2 · Plan original de herramientas e IOCs (2026-10-08)

Plan redactado el 2026-10-08; las marcas ✅ de cada bloque se han ido actualizando. Los tipos de activo habilitados son **dominio** y **URL**. Las herramientas eran entonces:

- WHOIS (RDAP)
- Subdominios (CT)
- Registros DNS
- Hosting (IP/ASN)
- Webs y capturas

A 2026-10-20 hay además «¿Sigue en línea?» (`liveness`), «Descubrimiento de rutas» (`dirbuster`) y «Contenido descargable» (`download`). Catálogo completo en [HERRAMIENTAS.md](HERRAMIENTAS.md).

Tamaños orientativos: **S** (≤1 día), **M** (2–4 días), **L** (≥1 semana).

## Principios que aplican a todo el plan

- **Nunca desde el worker:** todo lo que visita el sitio malicioso (HTTP, TLS, recorrido de rutas) se hace en el **contenedor de captura aislado** (`capture/runner`), igual que las capturas web.
- **Lo que no se descarga:** la consulta de servicios de terceros (RDAP, DNS, APIs de reputación) sí puede hacerse desde el worker. Lo que se toma de la web del sitio (kits, ficheros) solo se descarga si se guarda como evidencia, con su hash.
- **Claves de API:** las de servicios externos van en `.env` (`settings`). Si una herramienta no tiene clave, queda desactivada con un aviso claro, en lugar de fallar.
- **El analista decide:** las herramientas **proponen** (cambios de estado, activos nuevos, IOCs) y el analista confirma. Nada cambia el estado de un activo ni crea activos sin confirmación, salvo que se configure explícitamente.
- **Trazabilidad:** todo lo que aporte una herramienta queda en el registro de cambios con la herramienta y la ejecución, como ahora.

---

## Fase 1 · Cerrar el ciclo de vida

### 1.1 Comprobación de vida periódica · M · ✅ Hecho (2026-10-08)
Implementado como la herramienta `liveness` («¿Sigue en línea?»): ver CLAUDE.md. Filtro por estado de vida en la lista ✅ (2026-10-14, `?liveness=`). Pendiente de este bloque: reutilizar la detección de cambios de `web`.

> **Cambio (2026-10-15):** la periodicidad ya no es global por herramienta (`schedule_interval_hours`, eliminado). Las periódicas son **por activo** (`asset_tool_schedules`): las arranca un disparador en modo periódico o se fijan en el activo. `liveness` trae por defecto «al pasar a Solicitado → cada 6 h». Lo que sigue describe el diseño original. Ver «Periódicas por activo» en CLAUDE.md.

**Problema:** la programación periódica existe (`tool_configs.schedule_interval_hours` + Celery Beat), pero ninguna herramienta la tiene configurada, y ningún resultado se traduce en un cambio de estado.

- **Herramienta nueva `liveness` («¿Sigue en línea?»):** comprobación ligera, sin captura.
  - Se programa por defecto cada 6 h y también se lanza al pasar a «Solicitado».
  - Comprueba:
    - Que el DNS resuelve (NXDOMAIN o sin A/AAAA).
    - El estado RDAP: `clientHold`, `serverHold`, `redemptionPeriod`, `pendingDelete`.
    - La respuesta HTTP del dominio y de los hosts con web, en el contenedor aislado.
  - Para URLs, comprueba la URL concreta: código HTTP y si la página cambia a un aviso de suspensión.
- **Sugerencias de estado** en el detalle del activo, para confirmarlas con un clic:
  - Si está en «Solicitado» o «Confirmado» y deja de estar en línea, se sugiere **Retirado**, con el motivo («serverHold desde …», «NXDOMAIN desde …»).
  - Si está en «Retirado» y vuelve a responder, se sugiere **Reactivado**.
  - Configurable: aplicar el cambio automáticamente, con una nota de la herramienta en el historial.
- **Lista de activos:** indicador «en línea / caído / desconocido» con la fecha de la última comprobación.
- **Reutiliza** la detección de cambios de `web` cuando hay capturas.

### 1.2 Contacto de abuso del registro del TLD · S · ✅ Hecho, con otro alcance (2026-10-09)
**Hallazgo:** no hay ninguna fuente pública automatizable del contacto de abuso de los registros. El RDAP de IANA solo da el operador, su web y los contactos administrativo y técnico (a menudo personas). El RDAP del dominio no incluye al registro. `.es` y `.pt` no tienen RDAP de dominios.

**Implementado:**
- WHOIS identifica el operador del registro (nombre y web) vía IANA, también en TLD sin RDAP.
- La vía se nombra por el operador; la web y la ficha de IANA salen como enlaces informativos.
- «Añadir al catálogo» propone el alta del registro con la regla del TLD: el canal de abuso se añade **una vez por TLD**.

**Plan original (descartado en parte):**
- **Ampliar WHOIS (RDAP)** para obtener el operador del registro y su contacto de abuso:
  - de la entidad `registry` del RDAP del dominio, si la hay;
  - y, si no, del RDAP de IANA para el TLD (`https://rdap.iana.org/domain/<tld>`).
- **Resultado:** la vía «Registro del TLD» tendrá canal y se propondrá. Es clave en ccTLD como `.es`, `.pt` o `.uk`.
- **Catálogo:** sugerencia de alta del registro con la regla `tlds`, como con el resto de proveedores descubiertos.

---

## Fase 2 · IOCs: base común

Muchas herramientas de las fases siguientes producen indicadores, así que la lista de IOCs va antes que ellas.

### 2.1 Modelo y vista de IOCs · M · ✅ Hecho (2026-10-09)
Ver «IOCs» en CLAUDE.md. Las herramientas proponen IOCs (2026-10-14): DNS, web (URL raíz, indicadores de kit, destinos de datos, certificado TLS) y dirbuster; el analista los acepta y el avistamiento guarda la herramienta y la ejecución. Ver «IOCs propuestos» en CLAUDE.md.

- **Tabla `iocs`:**

  | Campo | Contenido |
  |---|---|
  | Tipo | `domain`, `url`, `ip`, `email`, `hash_sha256`, `telegram_bot`, `telegram_chat`, `webhook`, `wallet`, `phone`, `other` |
  | Valor | normalizado |
  | Origen | activo del que sale; herramienta y ejecución, o «manual» |
  | Avistamientos | primera y última vez |
  | Clasificación | etiquetas, TLP (`clear` / `green` / `amber` / `red`), confianza |
  | Notas | — |
  | Compartible | sí / no |
- **El mismo valor en varios activos es un solo IOC con varios avistamientos.** Así se ve que dos campañas comparten infraestructura.
- **Marcar como IOC desde la vista del activo:** botón junto a valores técnicos como IPs del hosting, NS, subdominios, URLs finales de las capturas o destinos de formularios. También se pueden añadir a mano.
- **Página `/iocs`:** lista virtualizada con filtros (tipo, cliente, TLP, compartible, origen) y búsqueda. Desde cada IOC se puede saltar a sus activos.

### 2.2 Exportación e integración · M · ✅ Exportación hecha (2026-10-14)
Ver «Exportación» en «IOCs» de CLAUDE.md: CSV, STIX 2.1 y MISP con los filtros de `/iocs`, solo compartibles y con TLP hasta el elegido (RED nunca). **Pendiente:** envío directo a MISP y OpenCTI, y exportar una selección.

- **Exportar** la selección o los filtros a:
  - **STIX 2.1**: bundle con `indicator` y `observed-data`, para OpenCTI;
  - **MISP**: evento JSON con atributos y etiquetas TLP;
  - **CSV**.
- **Envío directo opcional**, con URL y clave en `.env`:
  - MISP: crea o actualiza un evento por cliente o campaña.
  - OpenCTI: GraphQL API o conector.
- **Qué se envía:** solo los IOCs marcados como compartibles y con TLP que lo permita.

---

## Fase 3 · Análisis del phishing (contenido)

### 3.1 Formularios y destinos de los datos · L · ✅ Hecho en parte (2026-10-09)
- **Hecho:** formularios, campos sensibles, destinos de los datos, dominios de terceros e indicadores de kit, con botón IOC en cada hallazgo. **No se crean IOCs automáticamente**, por decisión del usuario: los indicadores y destinos aparecen como «IOCs propuestos» (2026-10-14) para aceptarlos. Ver «Capturas web» en CLAUDE.md.
- **Pendiente:**
  - envío de prueba con datos ficticios;
  - detección de la marca suplantada;
  - proponer como activos o vías los destinos de los datos;
  - guardar el HTML y el registro de red como evidencia.

- **Dónde:** en el contenedor de captura, durante la visita. Se registran las peticiones de red de la página y se analiza el DOM.
- **Qué detecta:**
  - **Formularios:** `action`, método y campos sensibles (contraseña, tarjeta, DNI, OTP).
  - **Destinos de los datos:** peticiones XHR/fetch/beacon a otros dominios, por ejemplo en el envío de un formulario de prueba con datos ficticios, solo si se habilita.
  - **Indicadores de kit:** tokens y chats de bots de Telegram (`api.telegram.org/bot…`), webhooks de Discord o Slack, `formsubmit.co`, Google Forms, Firebase o Supabase, paneles conocidos y carteras de criptomonedas.
- **Resultados:**
  - **IOCs propuestos** (fase 2).
  - **Activos propuestos**: el dominio que recibe los datos como nuevo activo.
  - **Vías de takedown nuevas** cuando el destino es una plataforma: Telegram, Discord, Google, Firebase…
- **Marca suplantada:** a partir del título, los textos, el favicon y los logotipos, se sugiere el cliente si coincide con uno existente.
- **Evidencia:** el HTML y el registro de red de la visita se guardan como evidencia, con su hash.

### 3.2 Certificado TLS · S · ✅ Hecho (2026-10-09)
Ver «Certificado TLS» en «Capturas web» de CLAUDE.md. Los dominios hermanos se marcan como IOC o se registran como activo a elección del analista.

- **Dónde:** en el contenedor de captura, durante la visita a cada host con HTTPS.
- **Qué obtiene:** emisor, número de serie, fechas y nombres alternativos (SAN).
- **Usos:**
  - los **SAN** que no son del dominio se proponen como activos relacionados o IOCs;
  - la fecha de emisión ayuda a fechar el inicio de la campaña;
  - es evidencia técnica.

---

## Fase 4 · Reputación

### 4.1 «¿Ya está marcado?» · M
- **Herramienta `reputation`** para el dominio, sus URLs y las URLs finales de las capturas:
  - **Sin clave:** URLhaus, OpenPhish, PhishTank (feed o API) y Netcraft (comprobación).
  - **Con clave gratuita:** Google Safe Browsing (Lookup API v4), VirusTotal y urlscan.io (búsqueda de escaneos públicos).
- **Detalle del activo:** muestra en qué listas está y desde cuándo.
- **Vías de takedown:**
  - Las listas de bloqueo donde ya aparece se marcan como «ya incluida» y no se proponen.
  - Se vuelve a ejecutar tras reportar, para saber cuándo lo han incluido.
- **Evidencia:** veredictos de terceros que se pueden citar en las denuncias.

---

## Fase 5 · Descubrimiento de rutas («dirbuster») · M ✅ Implementado

Herramienta `dirbuster` (ver CLAUDE.md → «Herramientas»). Resumen de lo construido: herramienta
**solo manual** para dominios y URLs; diccionario editable en Configuración → Herramientas (tabla `tool_wordlists`,
subida de `.txt` que reemplaza, con uno básico sembrado en la migración `0017`); sondeo en el
contenedor aislado (lanzador `POST /dirb`, runner `--dirb`) con detección de 404 blando, límites de
ritmo y anti-SSRF; las rutas que responden se guardan como «webs nuevas» (`web_captures.path`),
anidadas bajo su host en la caja «Webs», con captura completa bajo demanda. Parámetros por
ejecución en `ToolRun.params`.

Diseño original (para referencia):

- **Cuándo se puede lanzar:** solo sobre **webs identificadas con código HTTP válido**, que salen de la herramienta `web`. En dominios se elige el host o hosts a recorrer; en URLs se recorre su host y su ruta.
- **Diccionario precargado** (rutas típicas de kits de phishing, paneles, `.zip`, `.env`, `log.txt`, `/admin`, `/panel`, `/telegram.php`…):
  - Se **edita desde la página Herramientas**. Para ello hace falta un tipo de parámetro nuevo en `ToolSetting`, un texto largo o lista con un elemento por línea; hoy solo hay enteros.
- **Ejecución:**
  - En el contenedor aislado, con concurrencia y ritmo limitados.
  - Sigue las redirecciones y detecta páginas 404 personalizadas comparando con una ruta aleatoria.
  - Máximo de peticiones configurable.
- **Resultados:**
  - rutas que responden, con su código, tamaño y tipo;
  - kits (`.zip`) y logs propuestos como evidencia o IOC (hash);
  - paneles de administración marcados como hallazgo.

---

## Fase 6 · Dominios parecidos (typosquatting) · M
- **Dominios de la marca por cliente:** campo nuevo en Clientes.
- **Generación de variantes**, al estilo de dnstwist:
  - omisión, repetición, transposición y sustitución de caracteres;
  - homoglifos e IDN/punycode;
  - cambio de TLD, guiones y palabras añadidas (`-login`, `-soporte`, `-seguro`…).
- **Comprobación:** DNS (A, MX, NS) y RDAP, para saber si está registrado, si resuelve, si tiene correo y la fecha de alta. Opcionalmente, una captura de los activos.
- **Programación:** periódica, por ejemplo diaria. Las variantes **nuevas** o que **cambian** (se registran, empiezan a resolver o tienen MX) se proponen como activos del cliente, con un clic para darlas de alta.
- **Página por cliente:** variantes vigiladas y su estado.

---

## Fase 7 · Infraestructura relacionada · M–L
- **IP inversa:** otros dominios en las IPs del activo. Muy útil en hostings dedicados; poco útil en CDN y hosting compartido, donde se avisará.
- **DNS pasivo:** histórico de resoluciones del dominio y de sus IPs.
- **Pivotes por certificado** (SAN, número de serie) y **por NS/MX propios** del atacante.
- **Fuentes:** casi todas requieren clave y la mayoría son de pago (SecurityTrails, Validin, VirusTotal relations, urlscan, CIRCL Passive DNS para miembros). Se implementan como **proveedores conectables**: se usa el que tenga clave.
- **Resultados:** se proponen como activos o IOCs relacionados, con la relación indicada: «misma IP», «mismo certificado», «mismo NS».

---

## Orden propuesto y dependencias

| # | Bloque | Tamaño | Depende de |
|---|---|---|---|
| 1 | 1.1 Comprobación de vida | M | — |
| 2 | 1.2 Abuso del registro del TLD | S | — |
| 3 | 2.1 IOCs: modelo y vista | M | — |
| 4 | 3.1 Formularios y destinos | L | 2.1 |
| 5 | 3.2 Certificado TLS | S | 2.1 (opcional) |
| 6 | 2.2 Exportar a MISP/OpenCTI | M | 2.1 |
| 7 | 5 Dirbuster con diccionario ✅ | M | diccionario en `tool_wordlists`; `ToolRun.params` |
| 8 | 4.1 Reputación | M | claves de API |
| 9 | 6 Dominios parecidos | M | dominios de marca en Clientes |
| 10 | 7 Infraestructura relacionada | M–L | claves de API (de pago) |

**Herramientas para URLs:** la hoja de ruta propia (✅ contenido descargable, detección de plataforma, reputación, Wayback Machine, acortadores y urlscan.io) está en CLAUDE.md → Pendiente.

**Pendientes previos que siguen vigentes** (CLAUDE.md → Pendiente):
- casos y solicitudes por vía;
- alta masiva;
- habilitar más tipos de activo;
- mejoras del motor de vías.
