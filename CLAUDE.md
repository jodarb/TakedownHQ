# TakedownHQ

Aplicación web para gestionar takedowns de contenido malicioso o fraudulento: dominios, URLs, perfiles de redes sociales y otros activos online. Permite registrar los activos, documentar la evidencia, enviar y seguir las solicitudes de retirada a los proveedores responsables (registradores, hostings, plataformas de RRSS…) y comprobar si el contenido sigue activo.

Construida sobre la plantilla [AJBWebAppTemplate](https://github.com/jodarb/AJBWebAppTemplate).

## Dominio

Conceptos principales (orientativos, se concretan al diseñar los modelos):

- **Activo (asset):** el elemento cuya retirada se solicita. En la UI y en la documentación se llama siempre «activo», nunca «objetivo». Tipos: dominio, URL, perfil de RRSS, y otros que se añadan (apps, anuncios, cuentas de mensajería…).
- **Caso / takedown:** la solicitud de retirada de uno o varios activos, con su estado y su historial.
- **Proveedor:** entidad a la que se pide la retirada (registrador, hosting, CDN, plataforma de RRSS) y su vía de contacto (email de abuse, formulario web, API).
- **Evidencia:** capturas, WHOIS/RDAP, DNS, cabeceras HTTP y otros datos que justifican la solicitud.
- **Estado:** el ciclo de vida del caso, por ejemplo: detectado → solicitado → en curso → retirado / rechazado. Cada cambio de estado queda registrado con su timestamp UTC.

### Implementado

- **Clientes** (`models/client.py`): nombre único y notas. No se pueden borrar si tienen activos.
- **Activos** (`models/asset.py`): tipo, valor, plataforma opcional (Instagram, Google Play, WhatsApp…), cliente opcional y notas. Un mismo `(tipo, valor, cliente)` no se repite.
- **Edición de activos:** no hay edición completa ni borrado, ni en la UI ni en la API (no hay `PUT` ni `DELETE`).
  - Tras el alta solo cambian el **estado** (`POST /assets/{id}/status`, con historial) y el **cliente**, la **naturaleza**, las **notas** y la **fecha de detección** (`PATCH /assets/{id}`, que aplica solo los campos enviados).
  - El resto de propiedades las rellenan las herramientas.
  - En la cabecera del detalle (no en «Detalles»), cliente y naturaleza se cambian pulsando su valor, que abre un desplegable con buscador y scroll (`components/common/SearchableSelect.tsx`). Las notas van también en la cabecera, debajo del estado y el cliente (no en «Detalles»); se muestran siempre, aunque estén vacías, y se editan al pulsarlas.
- **Fechas del activo** (todas en UTC):
  - `created_at`: alta en la app.
  - `detected_at`: detección, opcional. En el detalle va con el resto de fechas y se edita al pulsarla (`InlineDateTime`); vaciarla la borra. No puede estar en el futuro.
  - `whois_created_at`: creación del dominio según WHOIS. Solo para el tipo dominio. La rellena la herramienta WHOIS (RDAP) o se introduce a mano.
- **Registrador** (`registrar`): solo para dominios. Lo rellena o corrige la herramienta WHOIS (RDAP) o se introduce a mano. Entra en la búsqueda de texto. En el detalle sustituye a «Plataforma», que los dominios no usan.
- **Subdominios** (`subdomain_count` y `subdomains`): solo para dominios. Los rellena la herramienta «subdomains». `AssetRead` lleva solo el recuento; el listado (hasta 5.000) se pide con `GET /assets/{id}/subdomains`. En el detalle, el número se despliega para ver el listado.
- **Contacto del registrador** (`registrar_iana_id`, `registrar_abuse_email`, `registrar_abuse_phone`): solo para dominios. Los rellena WHOIS a partir de la entidad `registrar` de RDAP y su contacto `abuse`, obligatorio en gTLD.
- **Hosting** (`hosting`): solo para dominios. Lista de IPs, cada una con su ASN, red, organización, país, CIDR, contacto de abuso y CDN si lo hay. `[]` significa que no resuelve. Lo rellena la herramienta «hosting». En «Detalles» se muestra un bloque por ASN (`HostingField`): un nombre (el del proveedor del catálogo con ese ASN; si no, la organización; si no, el nombre del AS), AS y país, sus IPs con IPv4/IPv6 (red y CIDR al pasar el ratón; a partir de 3, «+N IPs») y los contactos de abuso sin repetir.
- **Webs** (`websites`): solo para dominios. Lista de hosts (el dominio y sus subdominios) con web en la última ejecución de «web». Cada visita queda en la tabla `web_captures`, con su cadena de redirecciones, huellas, captura y cambio detectado. En «Detalles», debajo de los subdominios, se muestran el número de hosts con web, el de los que acaban (tras las redirecciones) en un código 2xx y el de **webs con indicios de phishing** (su última captura pide datos críticos o tiene indicadores de kit; en rojo si hay alguna, con el motivo al pasar el ratón), calculados con la última captura de cada host (`GET /assets/{id}/web-hosts`, que el detalle carga una vez y comparte con la caja de Webs).
- **IPv4 e IPv6** (detalle de dominios): las IPs a las que resuelve, sacadas de los registros A y AAAA de la herramienta «dns» (no hay campo propio), con su botón IOC.
- **URL raíz** (detalle de dominios): si hay web en la raíz del dominio, su URL final (tras redirecciones) y su código HTTP, sacados de la última captura de «web» para ese host (`GET /assets/{id}/web-hosts`), con su botón IOC.
- **Registros DNS** (`dns_records`): solo para dominios. Diccionario tipo → valores (A, AAAA, CNAME, MX, NS, TXT, SOA, CAA). `{}` significa que no resuelve (NXDOMAIN). Lo rellena la herramienta «dns».
- **Ciclo de vida** (`AssetStatus`): `detected` (Detectado) → `confirmed` (Confirmado) → `requested` (Solicitado) → `taken_down` (Retirado), con las ramas `rejected` (Rechazado), `reactivated` (Reactivado, cuando vuelve a estar en línea tras retirarse) y `discarded` (Descartado, falso positivo).
  - Las transiciones son libres.
  - El estado se cambia con `POST /assets/{id}/status`, que anota cada cambio en `asset_status_changes` con una nota opcional de hasta 500 caracteres (`STATUS_NOTE_MAX`). En la UI las notas se ajustan al ancho de la caja y crecen solo en vertical.
  - El alta crea la primera entrada del historial.
  - El historial también recoge los cambios de **cliente** y **naturaleza** (`field` = `client` / `nature`, con `from_value` y `to_value`; el cliente se guarda con su nombre de ese momento y la naturaleza con su valor de `AssetNature`). Los anota `PATCH /assets/{id}` solo si el valor cambia. El diagrama del ciclo de vida usa solo las entradas de estado.
- **Evidencias** (`models/evidence.py`, `features/assets/EvidenceCard.tsx`): ficheros que sube el analista para un activo, cada uno con título (obligatorio, 200 caracteres) y nota (opcional, 2.000).
  - `POST /assets/{id}/evidence` (multipart: `file`, `title`, `note`; requiere `python-multipart`) y `GET /assets/{id}/evidence` (de la más reciente a la más antigua). Máximo 50 MB por fichero (`EVIDENCE_MAX_BYTES`); los vacíos se rechazan.
  - Se guardan en el volumen `evidence` (`settings.evidence_dir`, `/data/evidence/<activo>/<evidencia>`), nunca con el nombre original, y con su SHA-256 y tamaño.
  - `GET /evidence/{id}/file` las sirve **siempre como adjunto**, como `application/octet-stream`, con `nosniff` y `CSP: sandbox`: una evidencia puede ser contenido malicioso (HTML de phishing, scripts…) y nunca se abre en el navegador.
  - En el detalle, la caja va debajo del ciclo de vida: formulario de subida y listado con scroll propio. No hay edición ni borrado.
- **Vistas (react-router):**
  - Barra lateral (en la lista y en el detalle): arriba, **alta rápida de activo** (`features/assets/QuickAssetForm.tsx`: solo tipo y valor; se asigna al cliente seleccionado y abre el detalle del activo creado); debajo, alta y listado de clientes. El alta completa sigue en el botón «Nuevo activo» de la lista.
  - `/`: lista de activos. Los filtros van en la URL (`?client=&type=&status=&liveness=&q=`), así que se conservan al volver del detalle y se pueden compartir. `liveness` filtra por el resultado de «¿Sigue en línea?»: `online`, `offline`, `unknown` (no se pudo comprobar) o `unchecked` (nunca comprobado; `asset_service.LIVENESS_FILTERS`).
  - `/assets/:assetId`: detalle de un activo, con sus datos, fechas, cambio de estado con nota e historial.
  - `/iocs`: lista de IOCs (ver «IOCs»).
- **Tipos de activo:** de momento solo se pueden dar de alta **`domain` y `url`** (`ENABLED_ASSET_TYPES` en `models/asset.py` y `ASSET_TYPES` en `features/assets/assetTypes.ts`; `AssetCreate` rechaza el resto). Se irán habilitando uno a uno. Los demás (`ip`, `social_profile`, `social_post`, `mobile_app`, `email`, `phone`, `marketplace_listing`, `other`) siguen en el enum, en la BD y en el código (normalizadores, vías de plataforma, Hosting para IPs), ocultos. Para habilitar uno: añadirlo a las dos listas y revisar su lógica.
- **Normalización** (`schemas/asset.py`): el valor se valida y normaliza según el tipo antes de guardarse. Se aceptan valores defanged, que se guardan refanged; los dominios en minúsculas y punycode, las IPs en forma canónica y los teléfonos en formato internacional compacto.

Para añadir un tipo de activo hay que tocar tres sitios a la vez: el enum `AssetType` en `models/asset.py` (y su normalizador si procede), una migración de Alembic con `ALTER TYPE asset_type ADD VALUE`, y `AssetType` en `types/assets.ts` junto con su entrada en `features/assets/assetTypes.ts`.

### Herramientas

- **Catálogo** en `backend/app/tools/`: cada herramienta es una subclase de `Tool` que declara:
  - `asset_types`: los tipos de activo a los que aplica.
  - `writes`: las propiedades del activo que puede modificar.
  - `default_config`: su configuración inicial.
  - `run(AssetSnapshot) -> ToolResult`: síncrono, se ejecuta en el worker y no toca la BD. Devuelve `changes` (propiedades a modificar) y `output` (resumen para la UI).
- **Configuración** (`tool_configs`, editable en `/tools`): activa o no, disparo al registrar, al cambiar a ciertos estados, ejecución periódica cada N horas y, en las que tocan al objetivo, «Salir por el VPS» (ver «Salida por el VPS»). La ejecución manual está siempre disponible en el detalle del activo.
- **Página `/tools`** (`features/tools/ToolsPage.tsx`): dos subsecciones en pestañas, en la URL (`?seccion=vps`): **Herramientas** (configuración de cada una, con un buscador por nombre, descripción, clave o tipo de activo, sin tildes; `?q=`) y **VPS de salida** (`VpsSection`). El enlace de periodicidad de cada herramienta en el detalle del activo abre `/tools?q=<nombre>`.
- **Tarjetas del detalle del activo** (`AssetToolTile`): todas las de una fila tienen el mismo alto y la cabecera una estructura fija (nombre, ejecuciones, periodicidad y línea de salida, reservada aunque esté vacía), para que queden alineadas.
- **Ejecución** (`tool_runs`): siempre en Celery (`tools.run`, `workers/tool_runner.py`). Los disparadores se lanzan desde `asset_service` (alta y cambio de estado) mediante `tool_service.dispatch`. Lo periódico lo encola Celery Beat (servicio `beat`, tarea `tools.schedule_due` cada 5 min) sobre los activos no descartados sin ejecución reciente. Solo «¿Sigue en línea?» trae intervalo por defecto (6 h); el resto se programan desde `/tools`. En el detalle del activo, cada herramienta indica si es periódica y cada cuánto («Periódica · Cada 6 horas»), con enlace a su configuración.
- **Ejecuciones huérfanas** (`tools.reap_orphaned`, cada 10 min y al arrancar el worker; `tool_service.reap_orphaned_runs`): se cierran como fallidas las «en curso» que ningún worker está procesando (se pregunta a los workers con `inspect().active()`; si ninguno responde, no se tocan) y las «pendientes» de hace más de 12 h (`STALE_PENDING`, mensaje perdido en la cola). Si no, quedarían colgadas y `schedule_due` dejaría de programar esa herramienta en el activo. `tools.run` tiene un tope de 12 h (`RUN_TIME_LIMIT`).
- **Cambios de estado desde una herramienta:** una herramienta puede devolver `ToolResult.status_change` (estado y nota). El runner lo aplica, lo anota en el historial y lanza los disparadores de cambio de estado, igual que un cambio manual. Las propiedades de `Tool.unlogged` se actualizan sin anotarse en el registro de cambios (p. ej. la hora de la última comprobación).
- **Log de cambios** (`asset_property_changes`): cada propiedad que modifica una herramienta guarda el valor anterior, el nuevo, la herramienta y la ejecución. En la UI, la propiedad muestra el icono de la herramienta mientras conserve ese valor.
- **Herramientas disponibles:**
  - `whois`, WHOIS (RDAP), para dominios: rellena `whois_created_at` y `registrar` y guarda además expiración, estado y nameservers en la ejecución. Usa el bootstrap RDAP de IANA y, para subdominios, sube al dominio registrado.
    - También rellena el **operador del registro del TLD** (`registry_name`, `registry_url`) a partir del RDAP de IANA (`rdap.tld_registry`, con caché por TLD).
    - IANA **no publica contactos de abuso de los registros**: solo el administrativo y el técnico, a menudo personas. El RDAP del dominio tampoco los da, así que no se usan.
    - En TLD sin RDAP de dominios (`.es`, `.pt`…) la ejecución no falla: guarda al menos el registro y anota el motivo.
  - `subdomains`, Subdominios (CT), para dominios: descubrimiento pasivo con Certificate Transparency. Usa crt.sh (con reintentos) y, si falla, la API pública de Cert Spotter, que sin clave admite unas 10 peticiones por hora y de la que solo se leen 5 páginas. Rellena `subdomain_count` y `subdomains`.
  - `hosting`, Hosting (IP/ASN), para dominios: resuelve A/AAAA, obtiene el ASN con el DNS de Team Cymru y la red y el contacto de abuso con RDAP del RIR (bootstrap de IANA). La organización es el `registrant` de tipo organización, nunca un *maintainer* de RIPE (`…-MNT`, que RDAP da en bloques sin objeto de organización, típico en IPv6); si no hay, se toma del nombre del AS (`as_org`: «RaiolaNetworks - Raiola Networks S.L., ES» → «Raiola Networks S.L.»). Marca como CDN los ASN de `tools/providers.py`. Analiza como máximo 8 IPs.
  - `dns`, Registros DNS, para dominios: usa dnspython contra los resolvers de `DNS_RESOLVERS` (por defecto 1.1.1.1 y 8.8.8.8, nunca el de la red local). NXDOMAIN no es un error: deja `dns_records = {}`. Si un tipo falla (timeout, SERVFAIL), conserva su valor anterior.
  - `web`, Webs y capturas, para dominios: ver «Capturas web» más abajo. Se lanza a mano y tiene el parámetro `max_hosts` (50 por defecto).
  - `liveness`, «¿Sigue en línea?», para dominios y URLs: al registrar, al pasar a «Solicitado» y cada 6 h. Comprueba:
    - **DNS:** NXDOMAIN o sin IPs.
    - **Estado RDAP del dominio registrado:** `client hold`, `server hold`, `redemption period`, `pending delete` o `inactive`; reutiliza `whois.fetch_domain`.
    - **HTTP:** en el contenedor aislado (`POST /check` del lanzador, sin captura). Cuenta como fuera de línea si no responde, si responde con 4xx/5xx o si muestra una página de cuenta suspendida.
  - Escribe `liveness_state` (`online` | `offline` | `unknown`), `liveness_reason` y `liveness_checked_at`.
  - **Sugerencia** (`AssetRead.status_suggestion`, regla `liveness_suggestion` en `models/asset.py`):
    - «Retirado» si un activo confirmado, solicitado o reactivado deja de estar en línea;
    - «Reactivado» si uno retirado vuelve.
  - **En la UI:** el detalle la muestra en «Cambiar estado», con un botón; la lista muestra un punto de color (rojo = en línea, verde = fuera de línea); y en «Detalles» está el campo «En línea».
  - **Cambio automático:** con el parámetro `auto_status` = 1, la herramienta aplica la sugerencia ella misma.
  - `dirbuster`, Descubrimiento de rutas, para dominios y URLs: prueba rutas de un diccionario sobre una web ya identificada. **Solo manual** (`Tool.manual_only`: ni disparadores ni periódica; `tool_service.dispatch`/`schedule_due` la ignoran). **No es una herramienta general del activo** (no sale en el grid de «Herramientas»): se lanza **por web** con el botón «Buscar rutas» de cada web de la caja «Webs» (en un dominio con muchas webs no tendría sentido recorrerlas todas a la vez). En dominios, cada web identificada (host alcanzable de la herramienta «web») tiene su botón; en URLs, la web es la propia URL y se recorre su host y el directorio de la ruta. El sondeo lo hace el contenedor aislado (lanzador `POST /dirb`, runner en modo `--dirb`): peticiones HTTP sin navegador, sin seguir redirecciones, con concurrencia y ritmo limitados, detección de 404 blando comparando con una ruta aleatoria y anti-SSRF (solo IPs públicas). Parámetros (`settings_schema`): `max_requests` (500), `concurrency` (8), `timeout_ms` (8000).
    - **Diccionario** (`tool_wordlists`, una fila por herramienta): una ruta por línea; se edita en `/tools` subiendo un `.txt` que **reemplaza** el anterior (`GET`/`PUT /tools/{key}/wordlist`, multipart; se ignoran líneas vacías y comentarios `#`; máx. 1 MB / 10.000 rutas). La migración `0017` siembra un diccionario básico. El worker lo pasa a la herramienta en `params["paths"]` (declarado con `Tool.needs_wordlist`).
    - **Resultados:** cada ruta que responde se guarda como una fila de `web_captures` con `path` no nulo (y `content_length`, `content_type`): son **«webs nuevas»** que aparecen **anidadas bajo su host** en la caja «Webs» (sublista «Rutas descubiertas»). No crea IOCs ni activos. El resumen de la ejecución destaca posibles paneles y archivos (`.zip`, `.sql`…).
    - **Captura bajo demanda:** cada ruta descubierta tiene un botón «Capturar» que relanza `dirbuster` con `params["capture_url"]`: una captura completa de esa URL (pantallazo, análisis de phishing y TLS, reutilizando el lanzador `POST /capture`, que ahora acepta también una URL), guardada como `web_capture` de esa `(host, path)`.
- **Parámetros de ejecución** (`ToolRun.params`, JSONB): los pasa la ejecución manual (`POST /assets/{id}/tools/{key}/runs` con cuerpo `{params}`). `tool_service.run_manually` los valida por herramienta (`_resolve_run_params`): en `dirbuster`, los host elegidos deben ser webs identificadas; en URLs el objetivo es la propia URL. `Tool.run(asset, settings, params)` los recibe ya resueltos.
- **Parámetros por herramienta:** `Tool.settings_schema` (`ToolSetting`: clave, etiqueta, valor por defecto, mínimo y máximo) y `ToolConfig.settings`. Se editan en la página de Herramientas y llegan a `Tool.run(asset, settings)` ya validados.
- **Utilidades compartidas:** RDAP (bootstrap de IANA para dominios e IPs, lectura de vCard, contacto de abuso) en `tools/rdap.py`; ASN de CDN y canales de escalado en `tools/providers.py`; dominio registrado de un host (`registrable_domain`) en `tools/domains.py`.
- **Propiedades de tipo lista:** el log no guarda la lista entera, sino un resumen del diff (`142 elementos · +3: a, b, c`). Si el contenido no cambia, no se registra nada. Los elementos que son diccionarios (`hosting`) se comparan por contenido y en el log se muestran por su `label`. Las de tipo diccionario de listas (`dns_records`) se registran por clave, como `dns_records.MX`.
- **Para añadir una herramienta:** crear la subclase en `app/tools/`, registrarla en `TOOLS` (`app/tools/__init__.py`) y darle icono y etiquetas en `frontend/src/features/tools/toolMeta.ts`. Si escribe una propiedad nueva del activo, añadirla a `FIELD_META`, y también al `AssetSnapshot` si alguna herramienta necesita leerla.

### IOCs

- **Modelo** (`models/ioc.py`):
  - `Ioc` lleva tipo, valor normalizado, TLP 2.0 (`clear` / `green` / `amber` / `red`, por defecto `amber`), confianza (`low` / `medium` / `high`), etiquetas, notas, `shareable` (por defecto sí) y primera y última vez visto.
  - `IocSighting` es cada aparición en un activo: origen (`manual` o la clave de la herramienta), `tool_run_id` y contexto («Hosting», «DNS · NS», «Web · host»…).
  - **Un valor es un solo IOC** (único por `type` + `value`) aunque aparezca en varios activos.
- **Tipos** (`IocType`, guardados como texto para añadir más sin migración): `domain`, `url`, `ip`, `email`, `hash_sha256`, `telegram_bot`, `telegram_chat`, `webhook`, `wallet`, `phone`, `other`. Se normalizan con los mismos normalizadores que los activos y admiten valores defanged (`schemas/ioc.normalize_ioc`).
- **API** (`/iocs`):
  - `GET` con filtros `type`, `tlp`, `shareable`, `client_id`, `asset_id` y `q`.
  - `POST` marca el valor: crea el IOC o reutiliza el existente y añade o actualiza el avistamiento; no pisa el TLP ni otras propiedades de un IOC existente.
  - `PATCH` cambia TLP, confianza, etiquetas, notas y si es compartible; `DELETE` borra el IOC.
  - `DELETE /iocs/{id}/sightings/{asset_id}` lo desmarca en un activo, y si se queda sin avistamientos se borra.
- **UI:**
  - En el detalle del dominio, botón «IOC» (`features/iocs/IocMarks.tsx`, con contexto de React) en:
    - los campos IPv4, IPv6 y URL raíz de «Detalles»;
    - los hallazgos del análisis de phishing de la caja «Webs»: indicadores de kit, destinos de los datos y dominios de terceros;
    - los dominios hermanos del certificado TLS.
    
    En ningún sitio más, por decisión deliberada: se irá ampliando poco a poco. Si ya está marcado, muestra su TLP.
  - Caja «IOCs» del activo (`AssetIocsCard`): lista de los marcados, en cuántos otros activos aparece cada uno y desmarcar. Sin alta manual.
  - Página `/iocs` (`IocsPage`): lista virtualizada con filtros en la URL; cada IOC se edita en un diálogo con sus avistamientos.
- **IOCs propuestos** (`services/ioc_suggestion_service.py`, `GET /assets/{id}/ioc-suggestions`, caja `IocSuggestionsCard` del detalle): lo que han encontrado las herramientas y aún no está marcado en el activo. **Las herramientas no crean IOCs: los proponen y el analista los acepta**, uno a uno o todos (`POST …/ioc-suggestions/accept`, con `items` o sin él). Se calculan al consultarse, con el mismo contexto que los botones «IOC»:
  - DNS: IPs de los registros A y AAAA;
  - Web (última captura de cada web y ruta): URL raíz del dominio, indicadores de kit, destinos de los datos y dominios hermanos del certificado;
  - Dirbuster: archivos (posibles kits) y paneles.

  No se proponen los dominios de terceros a los que llama la página (casi siempre CDNs y servicios legítimos). Al aceptar, el servidor recalcula las propuestas y marca solo las que coinciden: el avistamiento guarda la herramienta (`source`) y la ejecución (`tool_run_id`) de origen, que el cliente no puede fijar. Se marcan con TLP:AMBER.
- **Exportación** (`services/ioc_export.py`, `GET /iocs/export?format=csv|stix|misp&max_tlp=…` con los filtros de la lista; `GET /iocs/export/summary` dice cuántos saldrían; botón «Exportar» de `/iocs`, `IocExportDialog`):
  - **Qué sale:** solo los IOCs compartibles y con TLP hasta `max_tlp` (`clear`, `green` o `amber`, por defecto `amber`); **TLP:RED nunca**. No salen las notas ni los activos o clientes en que se vieron: son datos internos.
  - **CSV:** `type, value, tlp, confidence, tags, first_seen, last_seen, sightings`, con BOM para Excel. Los valores que empiezan por `=`, `@`, `+` o `-` se prefijan con `'` (inyección de fórmulas: vienen de webs maliciosas), salvo los números con signo (teléfonos, chats de Telegram).
  - **STIX 2.1** (librería `stix2`, para OpenCTI): por IOC, el observable, un `indicator` con su patrón, un `observed-data` (primera y última vez, número de avistamientos) y la relación `based-on`; marcas TLP 1.0 de STIX (CLEAR → WHITE), confianza 15/50/85 e identidad «TakedownHQ». IDs deterministas: reimportar actualiza en vez de duplicar. Telegram, carteras, teléfonos y «otro» no tienen objeto en STIX y solo salen en CSV y MISP. Comprobado contra los esquemas JSON oficiales de OASIS.
  - **MISP:** evento JSON de importación sin publicar y con distribución «solo tu organización», con el TLP más restrictivo de sus atributos; un atributo por IOC (`domain`, `url`, `ip-dst`, `email`, `sha256`, `phone-number` y `text` para el resto), con etiqueta `tlp:…` y las del IOC. UUID de atributo determinista. Comprobado con PyMISP.
- **Pendiente** (`docs/PLAN.md`, 2.2): envío directo a MISP/OpenCTI (con URL y clave en `.env`) y exportar una selección (hoy, los filtros).

### Capturas web

- **Hosts y visitas:** la herramienta `web` revisa el dominio más los subdominios que ya tenga el activo; no lanza la de subdominios y, si no hay lista, revisa solo el dominio. Para cada host prueba `https://host/` y, si falla, `http://host/`, siguiendo redirecciones. No recorre directorios.
- **Aislamiento:** cada visita se hace en un **contenedor efímero** que se crea y se destruye por host.
  - **Lanzador** (`capture/launcher`, servicio `capture-launcher`): es el único con el socket de Docker. Expone `POST /capture {host|target}`, `POST /check {target}` (host o URL http(s) sin credenciales; comprobación ligera con `--light`, sin captura de pantalla, para «¿Sigue en línea?»), `POST /dirb` y la gestión del túnel al VPS (ver «Salida por el VPS»), y crea siempre el mismo contenedor con una configuración endurecida y fija: usuario sin privilegios, sistema de archivos de solo lectura, `cap_drop ALL`, `no-new-privileges` y límites de memoria, CPU y procesos.
  - **Imagen de captura** (`capture/runner`, Chromium y Playwright): bloquea las peticiones a IPs privadas, de loopback o de enlace local (anti-SSRF). Devuelve la cadena de redirecciones (saltos HTTP 3xx y navegaciones por JavaScript o meta), el código HTTP, el título, la huella del texto visible normalizado, el hash perceptual (dHash de 64 bits) y la captura PNG.
- **Redes:**
  - `capture-control` (interna): solo el worker y el lanzador.
  - `takedownhq-sandbox`: solo los contenedores de captura, con salida a Internet. No ven la BD, Redis, el backend ni el lanzador.
  - **Cortafuegos del sandbox** (`capture/firewall`, servicio `sandbox-firewall`, `network_mode: host` con `NET_ADMIN`): reglas iptables en el host sobre el puente de nombre fijo `tdhq-sandbox` (`driver_opts` de la red). Rechaza lo que sale del puente hacia destinos no públicos (RFC 1918, CGNAT, loopback, enlace local/metadatos, documentación, multicast; también IPv6 ULA y enlace local) en la cadena `TDHQ-SANDBOX`, enganchada en `DOCKER-USER`, y todo lo que va al propio host (`INPUT`). Sin él, una página hostil llegaría a Postgres, Redis y la API publicados en el host o a la red local (el guard del runner no cubre WebSockets ni DNS rebinding). Reaplica las reglas cada 30 s; el lanzador no arranca hasta que está sano (fail-closed). `SANDBOX_FIREWALL_ALLOW` (CIDR separados por espacios) permite excepciones, p. ej. un VPS de salida en una red privada. El runner bloquea además los service workers, cuyas peticiones no pasan por su guard.
  - `takedownhq-egress` (interna): los contenedores de captura que salen por el VPS y el proxy del túnel (ver «Salida por el VPS»).
  - El worker nunca se conecta a los sitios.
- **Almacenamiento:** las capturas van al volumen `captures` (`settings.captures_dir`, en solo lectura en el backend, que las sirve en `GET /web-captures/{id}/screenshot`). Las filas van a `web_captures`; se guardan todas. Las lee `GET /assets/{id}/web-hosts` (última por host) y `GET /assets/{id}/web-captures` (historial paginado).
- **Detección de cambios** (`services/web_capture_service.compare`, respecto a la captura anterior del mismo host). Hay cambio si:
  - Cambia la disponibilidad (deja de responder o vuelve).
  - Cambian la URL final, el código HTTP o el título.
  - El aspecto cambia de forma apreciable (distancia dHash ≥ 10/64).
  - Cambia el texto visible y además el aspecto cambia algo (≥ 5/64).
  - El hash exacto del HTML no se usa: daría falsos positivos en cada visita.
  - Cada cambio se anota en el registro de cambios como `web.<host>`, con el estado anterior, el motivo y la marca de tiempo.
- **Análisis de phishing** (en cada visita completa, no en el modo ligero `--light`):
  - **El contenedor recoge** (`_analyze` en `capture/runner/capture.py`):
    - los formularios (`action`, método y campos, también los que están fuera de un `<form>`);
    - las peticiones de la página (hasta 300);
    - **indicadores de kit**, buscados con expresiones regulares en el HTML, el código de los scripts (hasta 25) y las URLs: tokens y chats de bots de Telegram, webhooks de Discord, Slack y webhook.site, formsubmit, formspree, getform, Google Forms, Firebase, Supabase, ngrok y trycloudflare.
  - **No envía nada al sitio:** ni siquiera datos de prueba.
  - **El worker** (`tools/phishing.analyze`) clasifica los campos por lo que piden: contraseña, tarjeta, CVV, caducidad, OTP/SMS, DNI/NIE, IBAN, correo, teléfono y usuario; los siete primeros son «críticos».
  - **Destinos de los datos:** formularios que envían a otro sitio y peticiones POST/PUT a terceros; también lista los dominios de terceros a los que llama la página.
  - **Dónde se guarda:** en `web_captures.analysis`.
  - **En la UI** (`PhishingAnalysis`, dentro de cada host de la caja «Webs»): qué datos pide, indicadores de kit y destinos de los datos, cada uno con su botón IOC. Formularios y terceros van plegados.
  - **No crea IOCs ni activos automáticamente:** decide el analista. Sus hallazgos salen en «IOCs propuestos» (ver «IOCs»).
- **Certificado TLS** (en cada visita completa):
  - **Obtención:** el contenedor (`_tls` en `capture/runner/capture.py`) abre su propia conexión TLS al puerto 443 del host, con SNI y sin validar. Solo a IPs públicas.
  - **Por qué una conexión propia:** Playwright no expone los SAN. El certificado se decodifica con `cryptography`.
  - **Datos:** emisor, sujeto, fechas, serie, huella SHA-256, si es autofirmado o está caducado, y los SAN (hasta 200).
  - **Dominios hermanos:** el worker (`tools/web._tls_summary`) añade `foreign_sans`, los SAN de otros dominios registrados distintos del del activo, sin el `*.` de los comodines. Suelen ser del mismo kit.
  - **Dónde se guarda:** en `web_captures.tls`.
  - **En la UI** (`TlsCertificate`, en cada host de «Webs»): el emisor, «emitido hace N días» (ayuda a fechar la campaña), los dominios hermanos destacados (cada uno con botón IOC y «+ Activo», que lo da de alta con el mismo cliente) y los SAN y la huella, plegados. Nada se crea solo.
- **Rutas descubiertas** (`web_captures.path` no nulo): las que encuentra la herramienta `dirbuster` (ver «Herramientas»). `GET /assets/{id}/discovered-routes` las da agrupables por host; la caja «Webs» las muestra anidadas bajo cada host (en URLs, el host sale solo con sus rutas). `hosts_summary` y `latest_for_host`→`latest_for(host, path)` tratan la raíz (`path` nulo) y las rutas por separado.
- **Mejoras pendientes:** runtime gVisor para los contenedores de captura en producción.

### Salida por el VPS

Para no revelar la IP del servidor al operador, las herramientas que **tocan al objetivo** (`web`, `liveness`, `dirbuster`; `Tool.supports_vps`) pueden salir por un **VPS propio con WireGuard**. Se activa **por herramienta** con el interruptor «Salir por el VPS» de su configuración en `/tools` (`ToolConfig.use_vps`) y vale para todas sus ejecuciones (manuales, por disparador y periódicas). Las demás (WHOIS, DNS, Hosting, Subdominios) consultan servicios públicos, no al objetivo, y salen siempre directas.

- **Un solo VPS** (`models/vps.VpsConnection`, tabla `vps_connection`, una fila). Protocolo genérico: se pega el **fichero de wg-quick** completo (`[Interface]` + un `[Peer]`); `vps_service.parse_wireguard` lo valida y lo traduce a las variables del proveedor `custom` de gluetun (si el endpoint es un nombre, se resuelve en el backend). La columna `protocol` (hoy solo `wireguard`) deja sitio a conectores de proveedores concretos más adelante.
- **Secreto:** la config nunca sale por la API; `GET /vps` da un resumen (nombre, endpoint, direcciones, clave pública del servidor). **Se guarda cifrada** con Fernet (`app/core/secrets.py`, prefijo `enc:v1:`) con la clave `SECRETS_ENCRYPTION_KEY` de `.env`, que nunca va a la BD (varias separadas por comas para rotarla: cifra con la primera). Sin clave no se guarda (error claro, nunca en claro). Si la clave falta o cambió, `GET /vps` responde 503 y las herramientas que salen por el VPS fallan (fail-closed); se arregla poniendo la clave buena o volviendo a guardar la config. Una config en claro de antes del cifrado se cifra al arrancar el backend (`vps_service.encrypt_legacy`). **La clave hay que guardarla con los backups de la BD:** sin ella, lo cifrado no se recupera.
- **API** (`/vps`): `GET`, `PUT` (`{name, config}`, reemplaza), `DELETE` (borra y retira el túnel), `POST /vps/check` (¿disponible? la misma comprobación que hace el worker antes de ejecutar: levanta el túnel si hace falta y comprueba que está sano) y `POST /vps/test` (además, la IP de salida). **UI:** subsección «VPS de salida» de `/tools` (`features/tools/VpsSection.tsx`), con un punto verde en la pestaña si está configurado.
- **Marca de salida en el detalle del activo** (`features/tools/VpsMark.tsx`): las herramientas que tocan al objetivo muestran siempre por dónde salen, en su tarjeta y junto a «Buscar rutas» de la caja Webs (`DirbusterVpsContext`):
  - «Salida directa» (neutra): no usa el VPS; enlaza a su configuración.
  - «VPS» verde: disponible. «VPS · no disponible» roja: la ejecución fallaría (motivo en el tooltip). Gris mientras se comprueba. Enlazan a la subsección del VPS.
  - La disponibilidad se pide (`POST /vps/check`) al abrir el activo y cada minuto, solo si alguna de sus herramientas sale por el VPS.
  - **Bloqueo:** si una herramienta sale por el VPS y no está disponible, se deshabilitan «Ejecutar», «Buscar rutas» y «Capturar». Las que salen directas nunca se bloquean por el estado del VPS (tampoco en el worker).
- **Túnel:** lo gestiona el lanzador bajo demanda (`POST /vps/ensure {env}`): crea el contenedor `takedownhq-vps` (gluetun, imagen fija), primero en `takedownhq-sandbox` (salida a Internet) y luego en `takedownhq-egress`, y espera a que su healthcheck diga que está sano. Si ya está sano con la misma config (hash en una etiqueta), no hace nada; si cambió o está caído, lo rehace. `GET /vps/status` dice si está sano; `POST /vps/down` lo retira. Al parar el lanzador se retira (si no, `docker compose down` no podría borrar las redes).
- **Fail-closed** (`workers/tool_runner.execute`):
  - Antes de ejecutar, `vps_service.ensure_tunnel`; si no hay VPS o el túnel no está sano, la ejecución **falla** sin tocar el activo. Nunca sale por la IP del servidor.
  - Los contenedores de captura van en `takedownhq-egress` (**interna**, sin Internet) con el proxy `http://takedownhq-vps:8888`. El lanzador solo admite ese proxy y la red la decide él según haya proxy o no.
  - Al acabar se vuelve a comprobar el túnel: si cayó a mitad, los resultados se **descartan** y la ejecución falla (si no, «no responde» marcaría webs caídas o sugeriría «Retirado» por un fallo nuestro).
  - La ejecución anota `output.vps` con el nombre del VPS.
- **Runner con proxy:** no resuelve DNS en local (sería una fuga al resolver del servidor); el anti-SSRF se limita a bloquear IPs literales no públicas y nombres locales. WebRTC va forzado por el proxy.
- **Recomendado en el VPS:** firewall que impida reenviar el tráfico del túnel a redes privadas y a `169.254.0.0/16` (metadatos del proveedor): un nombre que resuelva a una IP privada no se puede bloquear en el contenedor sin resolverlo.
- **Pendiente:** registrar la IP de salida en cada ejecución o captura; conectores de proveedores concretos.

### Proveedores y vías de takedown

- **Catálogo de proveedores** (`models/provider.py`, `/providers` en la API y en la UI):
  - **Datos:** nombre, `kinds` (registrar, registry, hosting, cdn, dns, mail, platform, blocklist), `asset_types` (vacío = todos), `channels` (`{kind: email|form|phone|web, value, label, preferred}`), notas y si está activo.
  - **Reglas para reconocerlo** (`match_rules`): `iana_ids`, `asns`, `ns_suffixes`, `mx_suffixes`, `host_suffixes` (dominios del servicio, para URLs, perfiles y correos), `platforms` (nombre en el campo «Plataforma» del activo) y `tlds`.
  - **Mantenimiento:** el catálogo se construye a mano, desde `/providers` o con los botones «Añadir al catálogo» de las vías. Las herramientas nunca escriben en él. En el entorno de desarrollo se vació (2026-10-08) para crearlo poco a poco. Ojo: la migración `0008` sigue precargando 30 proveedores conocidos (con canales públicos y estables) en una base de datos nueva.
  - Desactivar un proveedor (`active = false`) lo saca de las vías sin borrarlo.
- **Naturaleza del activo** (`nature`, opcional, la fija el analista para cualquier tipo):
  - `malicious_registration`: primero el registrador.
  - `compromised`: primero CDN y hosting; el registrador, al final.
  - `platform_abuse`: primero el servicio o plataforma.
  - Nunca se deduce: si el analista no la fija, es indeterminada (registrador primero y CDN/hosting justo detrás). La antigüedad WHOIS solo se muestra como aviso («registro reciente», 90 días o menos) y no cambia el orden.
- **Motor de vías** (`services/takedown_service.py`, `GET /assets/{id}/takedown-routes`): se calcula al consultarse y no se guarda. No sale a Internet: solo lee las propiedades que ya dejaron las herramientas (WHOIS → registrador; DNS → NS y MX; Hosting → IPs, ASN y CDN), la naturaleza y el catálogo. La UI lo vuelve a pedir al abrir el detalle y cada vez que cambia el activo. Son recomendaciones ordenadas, cada una con su motivo, notas, canales (primero los del catálogo y luego los de RDAP) y el proveedor reconocido (`provider_id`).
  - **Una vía por proveedor del catálogo** (`_merge_same_provider`): si el mismo proveedor aparece en varias vías (p. ej. Raiola como hosting y como DNS, o Cloudflare como registrador, CDN y DNS), se fusionan en la más prioritaria, que suma los canales y notas y lista los otros servicios en `also_kinds` (en la UI, «+ Proveedor DNS»).
  - **Origen de cada vía** (`found_by`): herramienta con la que se identificó (registrador → `whois`; DNS y correo → `dns`; CDN, hosting y plataforma por ASN → `hosting`) o `catalog` si sale solo del catálogo (registro del TLD, plataforma del activo, listas de bloqueo). Las vías fusionadas suman sus orígenes. En la UI, junto al proveedor, con el icono de la herramienta.
  - **En dominios se proponen siempre** el registrador, el hosting (o CDN / plataforma por ASN) y el proveedor DNS en cuanto la herramienta identifica quién es, tengan canal o no (`_DOMAIN_CORE_KINDS`); si no tienen canal, la UI lo avisa. Si coinciden en proveedor, se fusionan.
  - **El resto de vías solo se proponen si tienen canal de reporte** del propio proveedor, del catálogo o de las herramientas (`_has_report_channel`). No cuentan la queja ante ICANN (escalado) ni la ficha del TLD en IANA (informativa). Los proveedores identificados sin canal van aparte en `without_channel`: la UI los lista plegados («Identificados sin canal de reporte») con los botones para darlos de alta en el catálogo. La sugerencia de registrar el dominio de una URL (`suggest_domain`) se mantiene.
  - **Dominio:** CDN, registrador, hosting o plataforma (por ASN), DNS y correo de terceros (por NS/MX), registro del TLD (por catálogo e IANA) y escalado a ICANN.
  - **Registro del TLD:**
    - Se nombra por su operador (`registry_name`, p. ej. «Red.es»).
    - La ficha de IANA y la web del operador van como canales **informativos** (`TakedownChannel.informational`, discretos en la UI), que no cuentan para proponer la vía.
    - Su canal de abuso solo puede venir del catálogo. La propuesta de alta lleva el nombre del operador, la regla del TLD y su web en las notas; con un alta por TLD queda resuelto para todos sus dominios.
  - **IP:** CDN y hosting, a partir de la herramienta Hosting, que también aplica a IPs.
  - **URL:** la plataforma, si el host está en el catálogo. Si no, las vías del dominio cuando está registrado como activo (`via_asset_*`) o la sugerencia de registrarlo (`suggest_domain`, con botón en la UI).
  - **RRSS, apps, teléfonos, anuncios, correos y otros:** la plataforma por nombre o por dominio. Si no está en el catálogo, la vía pide añadirla. En correos se usa el dominio de la dirección como en las URLs.
  - **Listas de bloqueo:** las del catálogo aplicables al tipo, siempre en paralelo.
- **Proveedores descubiertos** (`suggest_provider` en cada vía): si una vía apunta a un proveedor que no está en el catálogo, lleva una propuesta de alta (`ProviderCreate`) con el nombre, el tipo, la regla para reconocerlo y los canales conocidos: ASN y abuso RDAP para CDN y hosting; IANA ID, email y teléfono de abuso para el registrador; sufijo de NS o MX para DNS y correo; TLD para el registro; nombre y dominio para plataformas. Solo se propone si hay una regla con la que reconocerlo, salvo los registradores, que se proponen aunque no tengan IANA ID ni canal: el catálogo los reconoce por IANA ID o, si no, por nombre equivalente (`Catalog.by_registrar`, con `name_key`), y el canal se completa después. En la UI sale el botón «Añadir al catálogo», que abre el formulario de proveedor rellenado; al guardarlo se recalculan las vías.
  - **Proveedor equivalente ya en el catálogo** (`suggest_existing_provider_id`): si el nombre descubierto equivale al de un proveedor del catálogo (`name_key`: sin forma jurídica ni sufijos como «-MNT», y de un dominio su etiqueta principal; «Raiola Networks S.L.», «RAIOLANETWORKS-MNT» y «raiolanetworks.es» → `raiolanetworks`), el botón principal es «Añadir a <proveedor>». Abre su ficha con los tipos, reglas y canales descubiertos ya añadidos (`mergeProvider` en `types/providers.ts`), y «Crear nuevo» queda como alternativa.
  - En el formulario de proveedor, las reglas se separan por línea, coma o espacio (salvo las plataformas, que admiten espacios).
- `tools/providers.py` solo guarda los ASN de CDN que usa la herramienta Hosting (las herramientas no acceden a la BD) y los canales de escalado (ICANN, ficha del TLD en IANA).

### Pendiente

- **Plan de trabajo de herramientas e IOCs:** [docs/PLAN.md](docs/PLAN.md) (comprobación de vida, abuso del registro del TLD, IOCs con exportación a MISP/OpenCTI, análisis de formularios, TLS, reputación, dirbuster, dominios parecidos e infraestructura relacionada).
- **Vías de takedown, mejoras detectadas:**
  - Si un registrador está en el catálogo solo por nombre y WHOIS descubre su IANA ID, ofrecer añadirlo a su ficha.
  - En el motor de vías, agrupar por ASN (y no por nombre) las IPs sin proveedor en el catálogo.
  - Revisar la lógica para el resto de tipos de activo (URL, RRSS, apps…): de momento solo se ha afinado para dominios.
  - Decidir si la migración `0008` debe dejar el catálogo vacío en instalaciones nuevas.
- **Vías de takedown, fase 4 (casos):** solicitudes por vía, plantillas por proveedor y tiempos de respuesta por proveedor.
- **Alta masiva de activos.** Aparcado: de momento el alta es de uno en uno. Diseño acordado:
  - **Entrada:** texto pegado, un activo por línea, con campos comunes al lote (cliente, estado inicial, detección, plataforma, notas). El tipo se autodetecta por línea (`guess_type`), con opción de forzarlo para todo el lote. El CSV queda para más adelante.
  - **Vista previa:** `POST /assets/bulk?dry_run=true` devuelve por línea el valor normalizado, el tipo y el resultado (nuevo / duplicado en el lote / ya registrado / inválido con motivo). Los duplicados se detectan después de normalizar.
  - **Confirmación:** el mismo endpoint sin `dry_run` hace un alta parcial (solo las líneas válidas) en una transacción, con `ON CONFLICT DO NOTHING`. El historial recibe la nota «Alta masiva (lote …)».
  - **Procesamiento síncrono,** con un límite de unas 5.000 líneas, porque no sale a la red.
  - **Validación compartida:** extraer de `schemas/asset.py` las funciones `normalize_value(type, raw)` y `guess_type(raw)`, que usarán tanto el alta individual como la masiva.

## Stack Tecnológico

- **Backend:** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async), Alembic, Uvicorn.
- **Workers & Async Tasks:** Redis + Celery.
- **Base de Datos:** PostgreSQL 16+.
- **Frontend:** React 19 / TypeScript, Vite, Tailwind CSS v4, shadcn/ui, Lucide Icons.
- **Orquestación:** Docker Compose para entorno de desarrollo y servicios de soporte.

---

## Estructura del Repositorio

```text
TakedownHQ/
├── docker-compose.yml
├── .env.example
├── README.md
├── docs/
│   ├── LogoTakedownHQ.png     # Logo original (PNG transparente, 2400×1792)
│   └── PLAN.md                # Plan de trabajo de herramientas e IOCs
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/
│   │   │       ├── endpoints/
│   │   │       └── router.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   └── database.py
│   │   ├── models/            # Modelos ORM SQLAlchemy
│   │   ├── schemas/           # Esquemas de validación Pydantic
│   │   ├── services/          # Lógica de negocio (parseo, ingestión, etc.)
│   │   ├── workers/           # Tareas en segundo plano (Celery)
│   │   └── main.py
│   ├── alembic/
│   ├── Dockerfile
│   ├── requirements.in        # Dependencias directas (editar aquí)
│   └── requirements.txt       # Lock generado con uv pip compile (no editar a mano)
└── frontend/
    ├── src/
    │   ├── assets/
    │   ├── components/
    │   │   ├── ui/            # Componentes atómicos de shadcn/ui
    │   │   └── common/        # Componentes reutilizables sin layout rígido
    │   ├── features/          # Funcionalidades de TakedownHQ (clients/, assets/…)
    │   ├── hooks/
    │   ├── lib/
    │   │   └── utils.ts       # Reexporta cn() (paquete `cn`) y helpers como formatUtc() o defang()
    │   ├── services/          # Clientes API (api.ts: request() + health)
    │   ├── types/             # Tipos TypeScript que reflejan los esquemas Pydantic
    │   ├── App.tsx
    │   ├── globals.css        # Tokens CSS, variables de color y fuentes
    │   └── main.tsx
    ├── Dockerfile
    ├── components.json        # Configuración de shadcn/ui
    ├── vite.config.ts         # Plugin de Tailwind v4, alias @/ y proxy /api
    └── package.json
```

---

## Directrices de Estilo Visual y Consistencia

Para garantizar una identidad visual uniforme entre distintas herramientas sin prefijar la estructura ni el layout:

1. **Tokens de Diseño:**
   - La paleta se define estrictamente mediante variables CSS en `frontend/src/globals.css` (modo oscuro por defecto, optimizado para entornos de análisis técnico y operaciones).
   - Tailwind v4: no existe `tailwind.config.ts`. Los tokens se exponen a Tailwind con `@theme inline` dentro de `globals.css`.
   - Colores semánticos para estados/severidad: `success`, `warning`, `info`, `destructive`.
   - Tipografía principal: sans-serif para UI (`Inter` o sistema) y monospace dedicada para hashes, logs, timestamps y rutas (`JetBrains Mono`).

   - **Logo:** el original está en `docs/LogoTakedownHQ.png` (fondo transparente, sirve en claro y oscuro). De él salen, recortados al contenido y centrados en un cuadrado, `frontend/public/logo.png` (256 px; en la cabecera, de 128 px de alto, se muestra a 112 px), `favicon.png` (64 px) y `apple-touch-icon.png` (180 px). Si cambia el original, hay que regenerarlos.

2. **Componentes UI (shadcn/ui):**
   - Utilizar únicamente componentes atómicos en `src/components/ui`.
   - **Desacoplamiento estructural:** No hay layout global compartido (sidebars, headers, navegación). Cada herramienta define el suyo en `App.tsx` según su caso de uso (lienzos a pantalla completa para grafos, paneles divididos para triage o vistas modulares). Los componentes de `components/common/` no deben asumir un layout concreto.

3. **Formatos de Datos Técnicos:**
   - Fechas y timestamps siempre en formato UTC o ISO 8601 explícito.
   - Textos técnicos (dominios, URLs, IPs, registros DNS, hashes SHA256) deben usar clase `font-mono text-xs` o `text-sm`.
   - Los dominios y URLs maliciosos se muestran **defanged** por defecto (`hxxps://ejemplo[.]com`) y nunca como enlaces clicables, salvo acción explícita del usuario.

---

## Convenciones de Desarrollo

### Integración continua
- **GitHub Actions** (`.github/workflows/ci.yml`), en cada push a `main` y en cada pull request, con los mismos comandos que en local: backend (Ruff sobre `backend` y `capture`, `alembic upgrade head` + `alembic check` y `pytest`, con un PostgreSQL 16 como servicio) y frontend (`npm ci`, Oxlint, typecheck y build). Acciones fijadas por hash de commit, con la versión en un comentario. Si el CI falla, se arregla antes de seguir.

### Backend (FastAPI / Python)
- **Lint:** Ruff, con la configuración en `backend/ruff.toml` (`capture/ruff.toml` la extiende) y la versión fijada en `requirements.in` (las reglas por defecto cambian entre versiones). `docker compose exec backend ruff check app tests` debe pasar limpio. Código a 100 columnas; solo se avisa a partir de 120. Las excepciones intencionadas llevan `# noqa: REGLA` con el motivo. No se usa `ruff format` (reformatearía buena parte del código).
- **Tests** en `backend/tests` (pytest + pytest-asyncio, `asyncio_mode = auto`): `docker compose exec backend pytest`. Cubren la lógica sin red: motor de vías de takedown, normalización de activos e IOCs, parser de WireGuard, detección de cambios de capturas y cierre de ejecuciones huérfanas. Los que necesitan BD usan la fixture `db` (`tests/conftest.py`): una base de datos propia, `<POSTGRES_DB>_test`, que se crea si no existe y se vacía tras cada test; nunca la de la aplicación. El catálogo de proveedores se sustituye con `monkeypatch`. Al cambiar esa lógica, añadir o ajustar su test.
- **Capas:** `app/tools` no importa de `app/services` (los servicios sí usan las herramientas). Lo que compartan va en `app/tools` (p. ej. `tools/domains.py`).
- Rutas tipadas estrictamente mediante esquemas de entrada y salida de Pydantic.
- Operaciones asíncronas (`async def`) para llamadas a base de datos y endpoints I/O.
- Todo lo lento o que sale a la red (WHOIS/RDAP, resolución DNS, capturas de pantalla, envío de solicitudes de takedown, comprobaciones periódicas de si el activo sigue en línea) se delega siempre a tareas en segundo plano (`backend/app/workers/`), nunca dentro de la petición HTTP.
- Migraciones gestionadas siempre con Alembic; evitar creación directa de esquemas sin control de versiones. Todo modelo nuevo debe importarse en `models/__init__.py` para que `alembic revision --autogenerate` lo detecte.
- Dependencias: añadir en `requirements.in` y regenerar el lock con `uv pip compile requirements.in --python-version 3.12 -o requirements.txt`. Nunca editar `requirements.txt` a mano.

### Frontend (React / TypeScript)
- **Lint:** [Oxlint](https://oxc.rs) (`frontend/.oxlintrc.json`, versión exacta en `package.json`): `docker compose exec frontend npm run lint` debe pasar sin avisos. Se usa Oxlint y no ESLint porque `typescript-eslint` necesita la API de compilador de TypeScript, que TypeScript 7 ya no publica. Reglas clave: `react/rules-of-hooks` y `react/exhaustive-deps` (dependencias que faltan), como errores. Desactivadas a propósito: `exhaustive-effect-dependencies` (los contadores `version`/`refreshKey` se ponen en las dependencias para forzar recargas), `set-state-in-effect` e `incompatible-library` (pensadas para el React Compiler, que no se usa). Para silenciar un caso concreto, `// oxlint-disable-next-line regla` con el motivo encima.
- **Componentes elegidos al renderizar** (p. ej. el icono de una herramienta): con `ToolIcon` (`features/tools/ToolIcon.tsx`) o `createElement`, no con `const Icon = toolIcon(…)` (la regla `static-components` lo marca). Los ficheros `.tsx` solo exportan componentes (Fast Refresh): helpers, constantes y contextos van en un `.ts` aparte (p. ej. `features/tools/vpsStatus.ts`).
- TypeScript en modo estricto (`strict: true`). Sin uso de `any`.
- Los tipos que reflejen contratos de la API deben mantenerse sincronizados con los esquemas Pydantic del backend.
- Para listados grandes (activos, casos, historial de comprobaciones), utilizar virtualización de filas (TanStack Virtual / Table).

---

## Piezas reutilizables

Heredadas de la plantilla:

- `GET /api/v1/health`: estado de PostgreSQL y Redis (`components/common/HealthIndicator.tsx` lo muestra en la UI).
- `hooks/useTheme.ts` + `components/common/ThemeToggle.tsx`: botón que alterna claro/oscuro (oscuro por defecto, persistido en `localStorage`, script anti-parpadeo en `index.html`).
- `components/common/StatusBadge.tsx`: badge de estado con los colores semánticos.
- `hooks/usePolling.ts`, `hooks/useDebouncedValue.ts`.
- `lib/utils.ts`: `cn`, `formatUtc`, `formatBytes`, `defang`.

---

## Comandos Habituales

### Entorno Docker (Local completo)
```bash
# Iniciar servicios (FastAPI, React, Postgres, Redis, Celery)
docker compose up -d

# Ver logs del backend y workers
docker compose logs -f backend worker

# Tras añadir dependencias npm (el contenedor ejecuta npm install al arrancar)
docker compose restart frontend

# Tras crear migraciones nuevas (se aplican al arrancar el backend)
docker compose restart backend

# Tras cambiar el script o la imagen de captura (capture/runner), el lanzador o el cortafuegos
docker compose up -d --build capture-runner capture-launcher sandbox-firewall

# Tras cambiar tareas de Celery o herramientas (el worker y beat no recargan en caliente)
docker compose restart worker beat

# Tras añadir dependencias Python
docker compose up -d --build backend worker beat

# Tests del backend (backend/tests, pytest)
docker compose exec backend pytest

# Lint del backend (Ruff) y del frontend (Oxlint) y typecheck
docker compose exec backend ruff check app tests
docker compose exec frontend npm run lint
docker compose exec frontend npm run typecheck
```

### Backend (Desarrollo local sin contenedor de app)
```bash
# Requiere Postgres y Redis: docker compose up -d db redis
cp .env.example .env
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
# Nueva migración tras cambiar modelos:
#   alembic revision --autogenerate -m "descripción"
uvicorn app.main:app --reload --port 8000
# En otra terminal:
celery -A app.workers.celery_app worker --loglevel=info
```

### Frontend (Desarrollo local)
```bash
cd frontend
npm install
npm run dev
```

### Componentes UI
```bash
# Añadir nuevos componentes atómicos de shadcn al frontend
cd frontend
npx shadcn@latest add button card dialog table input dropdown-menu
```

> Los componentes de shadcn importan `cn` desde el paquete `cn` (oficial de shadcn, sustituye a clsx + tailwind-merge). En el código propio, importar desde `@/lib/utils`, que lo reexporta.