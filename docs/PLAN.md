# Plan de trabajo: herramientas para dominios e IOCs

Plan redactado el 2026-10-08; las marcas ✅ de cada bloque se han ido actualizando. Los tipos de activo habilitados son **dominio** y **URL**. Las herramientas eran entonces:

- WHOIS (RDAP)
- Subdominios (CT)
- Registros DNS
- Hosting (IP/ASN)
- Webs y capturas

A 2026-10-20 hay además «¿Sigue en línea?» (`liveness`), «Descubrimiento de rutas» (`dirbuster`) y «Contenido descargable» (`download`). Catálogo completo en [HERRAMIENTAS.md](HERRAMIENTAS.md); errores abiertos en [REVISION-2026-10-20.md](REVISION-2026-10-20.md).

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
