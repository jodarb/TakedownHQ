# TakedownHQ

Aplicación web para gestionar takedowns de contenido malicioso o fraudulento: dominios, URLs, perfiles de redes sociales y otros activos online. Permite registrar los activos, documentar la evidencia, enviar y seguir las solicitudes de retirada a los proveedores responsables (registradores, hostings, plataformas de RRSS…) y comprobar si el contenido sigue activo.

Construida sobre la plantilla [AJBWebAppTemplate](https://github.com/jodarb/AJBWebAppTemplate).

**Documentación de apoyo** (en `docs/`; este fichero es la referencia detallada y manda si hay diferencias):
- [ARQUITECTURA.md](docs/ARQUITECTURA.md): servicios, redes, capas, ciclo de una ejecución y modelo de seguridad.
- [HERRAMIENTAS.md](docs/HERRAMIENTAS.md): catálogo de herramientas, valores por defecto y cómo añadir una.
- [API.md](docs/API.md): índice de endpoints por área.
- [MODELO-DATOS.md](docs/MODELO-DATOS.md): tablas, relaciones y enums.
- [INSTALACION.md](docs/INSTALACION.md): instalación en un servidor y operación (copias, restauración, actualización, problemas). El README es la presentación, con el mismo formato y secciones que el de IntelChecker, salvo «Secretos» (no aplica: TakedownHQ no usa claves de API).
- [PLAN.md](docs/PLAN.md): plan de trabajo en curso (casos, herramientas para URLs y el resto del plan de herramientas) y, debajo, el plan original de herramientas e IOCs.
- [todo.md](todo.md): pendientes fuera del plan en curso (errores abiertos, tests, alta masiva, usuarios…).

Al cambiar algo que aparezca en esos documentos (una herramienta, un endpoint, una tabla), actualízalos también.

## Dominio

Conceptos principales:

- **Activo (asset):** el elemento cuya retirada se solicita. En la UI y en la documentación se llama siempre «activo», nunca «objetivo». Tipos: dominio, URL, perfil de RRSS, y otros que se añadan (apps, anuncios, cuentas de mensajería…).
- **Caso / takedown:** **una petición de retirada a una vía** (proveedor y canal) de un activo, con su estado, su correo enviado, sus evidencias y su cronología (decisión del 2026-12-21). Un activo tiene varios, abiertos a la vez si se pide a varias vías en paralelo para agilizar la retirada (ver «Casos de takedown»). Ya no hay «solicitudes» aparte: el caso es la solicitud.
- **Proveedor:** entidad a la que se pide la retirada (registrador, hosting, CDN, plataforma de RRSS) y su vía de contacto (email de abuse, formulario web, API).
- **Evidencia:** ficheros que justifican la solicitud (subidos o guardados por una herramienta). Los datos técnicos (WHOIS/RDAP, DNS, capturas) quedan en el activo y en sus ejecuciones.
- **Estado:** el ciclo de vida **del activo** (ver «Ciclo de vida» abajo). Cada cambio queda registrado con su timestamp UTC.

### Implementado

- **Clientes** (`models/client.py`): nombre único y notas. No se pueden borrar si tienen activos.
- **Activos** (`models/asset.py`): tipo, valor, plataforma opcional (Instagram, Google Play, WhatsApp…), cliente opcional y notas. Un mismo `(tipo, valor, cliente)` no se repite.
- **ID visible** (`Asset.number`, `#12` en la UI; migración `0023`): incremental y **inmutable**. Lo genera la BD (identidad `GENERATED ALWAYS`: no admite valores al crear ni al actualizar) y el trigger `assets_number_immutable` rechaza además `SET number = DEFAULT`, así que no se puede cambiar ni con SQL a mano. Nunca se reutiliza tras borrar un activo. Los activos que ya existían se numeraron por fecha de alta. El trigger está en la migración y, para las BD creadas con `create_all` (tests), en un `DDL` del modelo. Segunda columna de la lista, tras la casilla de selección (ordenable); junto al tipo en la cabecera del detalle, y se puede buscar por él (`12` o `#12` en la búsqueda). El `id` (UUID) sigue siendo la clave interna y la de las URLs.
- **Edición de activos:** no hay edición completa (no hay `PUT`). El borrado solo existe como acción en masa desde la lista (ver «Acciones en masa»); no hay `DELETE` por activo ni botón en el detalle.
  - Tras el alta solo cambian el **estado** (`POST /assets/{id}/status`, con historial) y el **cliente**, la **naturaleza**, las **notas** y la **fecha de detección** (`PATCH /assets/{id}`, que aplica solo los campos enviados).
  - El resto de propiedades las rellenan las herramientas.
  - En la cabecera del detalle (no en «Detalles»), cliente y naturaleza se cambian pulsando su valor, que abre un desplegable con buscador y scroll (`components/common/SearchableSelect.tsx`). Las notas van también en la cabecera, debajo del estado y el cliente (no en «Detalles»); se muestran siempre, aunque estén vacías, y se editan al pulsarlas.
- **Fechas del activo** (todas en UTC):
  - `created_at`: alta en la app.
  - `detected_at`: detección, opcional. En el detalle va con el resto de fechas y se edita al pulsarla (`InlineDateTime`); vaciarla la borra. No puede estar en el futuro.
  - `whois_created_at`: creación del dominio según WHOIS. Para dominios y URLs. La rellena la herramienta WHOIS (RDAP) o se introduce a mano.
- **Datos de dominio en URLs:** las propiedades de dominio (registrador y su contacto, registro del TLD, hosting, DNS, subdominios, webs, creación WHOIS) valen también para las URLs: las herramientas de dominio se ejecutan sobre la URL y consultan su host o su dominio (ver «Herramientas»), y el detalle de una URL muestra casi los mismos campos que el de un dominio. Si el host de la URL es una IP, WHOIS, DNS y Subdominios no aplican (la ejecución termina sin cambios y con una nota); Hosting analiza esa IP.
- **Registrador** (`registrar`): para dominios y URLs. Lo rellena o corrige la herramienta WHOIS (RDAP) o se introduce a mano. Entra en la búsqueda de texto. En el detalle de una URL se muestran los dos; en el de un dominio, «Plataforma» solo si la tiene (un dominio alojado en una plataforma, p. ej. `banco.netlify.app`).
- **Subdominios** (`subdomain_count` y `subdomains`): para dominios y URLs (en URLs, los del dominio registrado; «Subdominios del dominio» en el detalle). Los rellena la herramienta «subdomains». `subdomain_count` es el total encontrado; el listado guardado tiene como máximo `max_subdomains`. `AssetRead` lleva solo el recuento; el listado se pide con `GET /assets/{id}/subdomains`. En el detalle, el número se despliega para ver el listado, **de 10 en 10** («Ver 10 más»), con buscador a partir de 15 y «Copiar listado» (completo).
- **Contacto del registrador** (`registrar_iana_id`, `registrar_abuse_email`, `registrar_abuse_phone`): para dominios y URLs. Los rellena WHOIS a partir de la entidad `registrar` de RDAP y su contacto `abuse`, obligatorio en gTLD.
- **Hosting** (`hosting`): para dominios, URLs (las IPs del host) e IPs. Lista de IPs, cada una con su ASN, red, organización, país, CIDR, contacto de abuso y CDN si lo hay. `[]` significa que no resuelve. Lo rellena la herramienta «hosting». En «Detalles» se muestra un bloque por ASN (`HostingField`): un nombre (el del proveedor del catálogo con ese ASN; si no, la organización; si no, el nombre del AS), AS y país, sus IPs con IPv4/IPv6 (red y CIDR al pasar el ratón; a partir de 3, «+N IPs») y los contactos de abuso sin repetir.
- **Webs** (`websites`): para dominios y URLs (en URLs, el host de la URL si responde). Lista de hosts (el dominio y sus subdominios) con web en la última ejecución de «web». Cada visita queda en la tabla `web_captures`, con su cadena de redirecciones, huellas, captura y cambio detectado. En «Detalles», debajo de los subdominios, se muestran el número de hosts con web, el de los que acaban (tras las redirecciones) en un código 2xx y el de **webs con indicios de phishing** (su última captura pide datos críticos o tiene indicadores de kit; en rojo si hay alguna, con el motivo al pasar el ratón), calculados con la última captura de cada host (`GET /assets/{id}/web-hosts`, que el detalle carga una vez y comparte con la caja de Webs).
- **IPv4 e IPv6** (detalle de dominios y URLs): las IPs a las que resuelve, sacadas de los registros A y AAAA de la herramienta «dns» (no hay campo propio), con su botón IOC.
- **URL raíz** (detalle de dominios): si hay web en la raíz del dominio, su URL final (tras redirecciones) y su código HTTP, sacados de la última captura de «web» para ese host (`GET /assets/{id}/web-hosts`), con su botón IOC. En URLs, primero **«Redirección»** (de la última captura de la URL): «No» con su código HTTP o «Sí» con un desplegable de las URLs por las que pasa y su código (`RedirectChain`, el mismo de la caja «Webs»); solo si redirige se muestra debajo **«URL final»**, a dónde acaba.
- **Contenido descargable** (detalle de URLs, `features/assets/DownloadField.tsx`): resultado de la última ejecución correcta de `download`: «Sí» con el tipo real, el tamaño, el nombre, si lleva macros y el SHA-256 (con su botón IOC), o «No» con el motivo (página web, 404…). El fichero está en Evidencias.
- **Indicios de phishing** (detalle de URLs): «Sí» / «No» según la última captura de la URL (pide datos críticos o tiene indicadores de kit), con el motivo al pasar el ratón. Sustituye a los recuentos de webs de los dominios.
- **Dominio** (detalle de URLs y dominios, `features/assets/DomainTreeField.tsx`): **en árbol** (2026-12-10), arriba el dominio registrado y, debajo, cada subdominio un nivel más a la derecha (con una flecha) hasta el host de la URL o el propio dominio, sin etiquetas de tipo; los intermedios solo si ya son activos. De `GET /assets/{id}/domain` (`asset_service.domain_link`; 422 para otros tipos). Si ya es un activo, su nombre enlaza a él (si hay varios, al del mismo cliente); el propio activo va sin enlace; si no, un botón «+» lo da de alta con el mismo cliente, y se recalculan las vías de takedown. En un dominio que ya es el dominio registrado no se muestra (sería él solo). Si el host de una URL es una IP, no hay dominio.
- **Registros DNS** (`dns_records`): para dominios y URLs (los del host). Diccionario tipo → valores (A, AAAA, CNAME, MX, NS, TXT, SOA, CAA). `{}` significa que no resuelve (NXDOMAIN). Lo rellena la herramienta «dns».
- **Ciclo de vida** (`AssetStatus`): `detected` (Detectado) → `confirmed` (Confirmado) → `requested` (Solicitado) → `taken_down` (Retirado), con las ramas `rejected` (Rechazado), `reactivated` (Reactivado, cuando vuelve a estar en línea tras retirarse) y `discarded` (Descartado, falso positivo).
  - Las transiciones son libres.
  - El estado se cambia con `POST /assets/{id}/status`, que anota cada cambio en `asset_status_changes` con una nota opcional de hasta 500 caracteres (`STATUS_NOTE_MAX`). En la UI las notas se ajustan al ancho de la caja y crecen solo en vertical.
  - El alta crea la primera entrada del historial.
  - El historial también recoge los cambios de **cliente** y **naturaleza** (`field` = `client` / `nature`, con `from_value` y `to_value`; el cliente se guarda con su nombre de ese momento y la naturaleza con su valor de `AssetNature`). Los anota `PATCH /assets/{id}` solo si el valor cambia. El diagrama del ciclo de vida usa solo las entradas de estado.
- **Evidencias** (`models/evidence.py`, `features/cases/CaseEvidence.tsx`): ficheros de un activo, cada uno con título (obligatorio, 200 caracteres) y nota (opcional, 2.000). Los sube el analista o los guarda una herramienta.
  - **Guardadas por herramientas** (`ToolResult.files` → `evidence_service.store_tool_file`, en el runner; migración `0026`): llevan `tool_key` y `tool_run_id`, y en la caja salen con la etiqueta de la herramienta (su nota, defanged). El runner comprueba que el contenido coincide con su SHA-256, respeta el máximo de `evidence_max_mb` y **no repite** un fichero que el activo ya tenga (mismo SHA-256); el resultado queda en `output.evidence` de la ejecución. Hoy: «Contenido descargable». El worker monta el volumen `evidence` para esto.
  - `POST /assets/{id}/evidence` (multipart: `file`, `title`, `note`; requiere `python-multipart`) y `GET /assets/{id}/evidence` (de la más reciente a la más antigua). Máximo por fichero en la configuración general (`AppSettings.evidence_max_mb`, 50 MB por defecto; la UI muestra el valor configurado); los vacíos se rechazan.
  - Se guardan en el volumen `evidence` (`settings.evidence_dir`, `/data/evidence/<activo>/<evidencia>`), nunca con el nombre original, y con su SHA-256 y tamaño.
  - `GET /evidence/{id}/file` las sirve **siempre como adjunto**, como `application/octet-stream`, con `nosniff` y `CSP: sandbox`: una evidencia puede ser contenido malicioso (HTML de phishing, scripts…) y nunca se abre en el navegador.
  - **Cada evidencia es de un caso** (`Evidence.case_id`, migración `0033`; decisión del 2026-12-21) y se ve y se anexa dentro de su caso («Anexar evidencia»: un fichero nuevo con título y nota, o ficheros del activo). **Las que guardan las herramientas** (y la subida en masa) **son del activo** (`case_id` nulo) hasta que se anexan a un caso desde el propio caso; en la caja «Takedown» salen plegadas en «Ficheros del activo sin caso». Al borrar un caso (solo los pendientes de enviar), sus evidencias vuelven al activo. Anexar una evidencia no interpreta el fichero: el correo enviado va en su propia zona (ver «Casos de takedown»). `POST /assets/{id}/evidence` admite `case_id` (del mismo activo; si no, 404). No hay edición ni borrado.
- **Vistas (react-router):**
  - Barra lateral (en la lista y en el detalle): arriba, **alta rápida de activo** (`features/assets/QuickAssetForm.tsx`: solo tipo y valor; se asigna al cliente seleccionado y abre el detalle del activo creado); debajo, alta y listado de clientes. El alta completa sigue en el botón «Nuevo activo» de la lista.
  - `/`: lista de activos. Los filtros y el orden van en la URL (`?client=&type=&status=&liveness=&q=&sort=&order=`), así que se conservan al volver del detalle y se pueden compartir.
    - **Orden por columnas** (`GET /assets?sort=&order=`, `asset_service.SORT_COLUMNS`: ID, tipo, valor, estado, en línea, plataforma, cliente, detección, WHOIS y alta): se ordena en el servidor (la lista se carga por páginas), con los vacíos siempre al final y, a igualdad, los más recientes primero. Tipo y estado siguen el orden de su enum (el estado, el del ciclo de vida); «En línea», en línea → fuera de línea → no se pudo comprobar, con los nunca comprobados al final. Por defecto, alta descendente (no se escribe en la URL). En la cabecera (`SortHeader` de `AssetsTable.tsx`) cada columna lleva dos flechas siempre visibles y apagadas; en la activa se ilumina la del sentido. El primer clic ordena ascendente (las fechas, descendente) y el siguiente invierte.
    - **Apagar periódicas** / **Reanudar periódicas** (botón de seguridad, en amarillo; `POST /assets/bulk/periodic {ids, enabled}`, `bulk_service.set_periodic`): apaga las periódicas en marcha de los seleccionados (`ScheduleStop.MANUAL`) y cancela sus ejecuciones periódicas pendientes (las en curso terminan; `BulkResult.cancelled_runs`), o reanuda las apagadas. No toca la configuración de las herramientas ni otros activos. Ver «Periódicas por activo».
    - **Activos reactivados** (`status = reactivated`): la fila se resalta (fondo rojo suave y barra roja a la izquierda); la columna «Aviso» (tras «Estado», sin orden) muestra el texto «Vuelve tras retirada» en rojo (motivo en el tooltip; texto y no icono, decidido el 2026-10-20: los iconos no se entendían). `statusAlert` de `assetColumns.ts` decide el aviso. Desaparece al cambiar el estado (p. ej. a Solicitado al volver a denunciarlo); no hay campo de «revisado».
    - **Marca de periódicas** (columna estrecha tras la casilla, `PeriodicMark`; criterio en `features/tools/periodic.ts`, el mismo que `schedule_due`): refleja las periódicas reales de cada activo (`AssetRead.schedules`). Icono de repetición siempre visible. Con periódicas en marcha va dentro de un **círculo relleno** (para que destaque a simple vista): verde si alguna se ejecuta, amarillo si las que tiene en marcha están en pausa (herramienta inactiva, activo descartado o sin permiso para salir por la IP del servidor). Sin relleno: reloj tachado (gris) si solo tiene periódicas apagadas, y el icono muy tenue si no tiene ninguna. En el tooltip, cuáles, cada cuánto, desde qué disparador y por qué están apagadas.
    - **Anchos de columna** (`features/assets/assetColumns.ts`): ajustados al contenido de los activos cargados. Como las filas están virtualizadas (cada una es una rejilla independiente), el navegador no puede hacerlo solo: se mide con un canvas el texto más largo de cada columna con la fuente de la tabla (se recalcula cuando cargan las fuentes), con un mínimo para que quepa la cabecera con sus flechas, un margen fijo y un máximo por columna (lo que pase se recorta con «…»). Son anchos fijos, sin columnas elásticas: si sobra espacio, queda a la derecha.
    - **Acciones en masa** (`features/assets/BulkActions.tsx`, API `POST /assets/bulk/{status|patch|evidence|delete}` en `endpoints/asset_bulk.py`, registrado antes que `/assets`; `services/bulk_service.py`; máx. 2.000 activos): casilla por fila y en la cabecera (marca o desmarca todos los cargados). La selección se conserva al cargar más o reordenar y se vacía al cambiar los filtros. Con algo seleccionado aparece una barra con: **cambiar estado** (con nota; si lanzaría herramientas por la IP del servidor, se pregunta una vez para todo el lote con `DirectEgressContext.confirmAuto`), **asignar cliente**, **cambiar naturaleza** (con su historial, como el PATCH de un activo), **añadir nota** (se añade al final de las notas de cada uno con la fecha, `[AAAA-MM-DD HH:MMZ] …`; no borra lo anterior), **adjuntar evidencia** (una copia del mismo fichero por activo), **apagar periódicas** / **reanudar periódicas** (ver abajo) y **eliminar**. Cada acción reutiliza la lógica de un activo y sigue con el resto si uno falla; el resultado (`BulkResult`) dice cuántos se aplicaron y cuáles se omitieron (ya estaban así), fallaron (p. ej. ya existe el mismo activo para ese cliente) o ya no existían.
    - **Eliminar** pide escribir «ELIMINAR». Borra cada activo con todo lo suyo (historial, ejecuciones, capturas, evidencias y avistamientos de IOCs, en cascada en la BD) y los IOCs que se queden sin avistamientos. Los ficheros de evidencias los borra el backend; las capturas, el worker (tarea `assets.purge_captures`, porque el backend monta `captures` en solo lectura). No se puede deshacer. `liveness` filtra por el resultado de «¿Sigue en línea?»: `online`, `offline`, `unknown` (no se pudo comprobar) o `unchecked` (nunca comprobado; `asset_service.LIVENESS_FILTERS`).
  - `/assets/:assetId`: detalle de un activo, con sus datos, fechas, cambio de estado con nota e historial. La cabecera (ID, tipo, valor, estado, cliente, naturaleza y notas) ocupa todo el ancho; debajo, la columna izquierda empieza por el **diagrama del ciclo de vida**, que es donde se cambia el estado; a su derecha, el historial de estados (300 px), del mismo alto que el ciclo de vida y con scroll propio. Debajo, a todo el ancho: «Detalles» (2 columnas con título: a la izquierda «Dato del artefacto», con tipo, valor, en línea, IPs, redirección, DNS, subdominios y webs; a la derecha «Dato del estado», con las fechas, y debajo «Dato del proveedor», con plataforma, registrador, registro del TLD y hosting), «Takedown» (casos, vías y evidencias), Webs, herramientas y registro de cambios.
  - `/iocs`: lista de IOCs (ver «IOCs»).
  - `/settings`: Configuración (ver «Configuración»).
  - `/users`: usuarios y auditoría, con `user.manage` o `audit.read` (ver «Usuarios, permisos, visibilidad y auditoría»).
- **Tipos de activo:** de momento solo se pueden dar de alta **`domain` y `url`** (`ENABLED_ASSET_TYPES` en `models/asset.py` y `ASSET_TYPES` en `features/assets/assetTypes.ts`; `AssetCreate` rechaza el resto). Se irán habilitando uno a uno. Los demás (`ip`, `social_profile`, `social_post`, `mobile_app`, `email`, `phone`, `marketplace_listing`, `other`) siguen en el enum, en la BD y en el código (normalizadores, vías de plataforma, Hosting para IPs), ocultos. Para habilitar uno: añadirlo a las dos listas y revisar su lógica.
- **Normalización** (`schemas/asset.py`): el valor se valida y normaliza según el tipo antes de guardarse. Se aceptan valores defanged, que se guardan refanged; los dominios en minúsculas y punycode, las IPs en forma canónica y los teléfonos en formato internacional compacto.

Para añadir un tipo de activo hay que tocar tres sitios a la vez: el enum `AssetType` en `models/asset.py` (y su normalizador si procede), una migración de Alembic con `ALTER TYPE asset_type ADD VALUE`, y `AssetType` en `types/assets.ts` junto con su entrada en `features/assets/assetTypes.ts`.

### Usuarios, permisos, visibilidad y auditoría (2026-10-20)

- **Usuarios locales** (`models/user.py`, tablas `users` y `user_sessions`; migración `0027`): usuario en minúsculas, nombre opcional, rol, permisos adicionales, contraseña argon2id (`core/security.py`, mínimo 12), activo, contraseña temporal (`must_change_password`), bloqueo tras 5 fallos durante 15 min. **No se borran: se desactivan** (conserva la autoría). Sin MFA de momento.
- **Sesión** (`services/auth_service.py`, `api/v1/endpoints/auth.py`): cookie HttpOnly, `Secure` (`SESSION_COOKIE_SECURE`) y `SameSite=Strict` con un token aleatorio cuyo SHA-256 está en `user_sessions`. Caduca tras `SESSION_IDLE_HOURS` (8) sin actividad o `SESSION_MAX_DAYS` (7). Desactivar, cambiar o resetear la contraseña cierra las sesiones. Con contraseña temporal, toda la API responde 403 salvo `/auth/*`.
- **Roles y permisos** (`core/permissions.py`): `reader` (solo lee y exporta IOCs), `analyst` (`asset.write`, `tool.run`, `ioc.write`, `provider.write`), `admin` y `master` (todos). Permisos adicionales por usuario (`GRANTABLE`): hoy, `ioc.delete` para analistas. **Los endpoints comprueban permisos, nunca roles.** `api/v1/router.py` pone `current_user` a todos los routers salvo `/health` y `/auth`; cada endpoint que modifica algo lleva `require(Perm.X)` (en el decorador o como parámetro si necesita el usuario). **Al añadir un endpoint que modifica algo, ponerle su permiso** y añadirlo a la tabla de [docs/API.md](docs/API.md). Desmarcar el último avistamiento de un IOC lo borraría: sin `ioc.delete`, 403 (`ioc_service.LastSightingError`).
- **Reglas entre usuarios** (`services/user_service.py`): admins y masters gestionan usuarios; **solo un master crea, edita, desactiva o resetea masters** (y da el rol master); nadie cambia su propio rol ni se desactiva; siempre queda un master activo.
- **Master inicial** (`app/cli.py`): `python -m app.cli ensure-master` en cada arranque del backend (compose, tras las migraciones; si falla, el backend arranca igual). Usa `MASTER_USERNAME` (`admin`) y `MASTER_PASSWORD`. **Sin contraseña, `admin` / `admin`** (como IntelChecker, decidido el 2026-12-10; `user_service.DEFAULT_PASSWORD`, que no cumple el mínimo, así que ningún otro usuario puede tenerla): no obliga a cambiarla, pero mientras se use `Me.default_password` es verdadero y la cabecera muestra un aviso amarillo bajo el logo con «Cambiar contraseña» (`DefaultPasswordWarning.tsx`), y cada arranque lo avisa en el log. Con `MASTER_PASSWORD`, contraseña temporal. Nunca toca un usuario que ya existe. Recuperación: `python -m app.cli reset-password <usuario> [--master]`.
- **Auditoría** (`core/audit.py`, middleware `audit_middleware`; página `/audit`, solo `audit.read`: admins y masters). Cuatro registros (2026-12-10):
  - **Actividad, administración y usuarios** (tabla `audit_log`, `GET /audit?category=activity|admin|users`, `GET /audit/actions?category=`): cada petición que modifica algo de un usuario con sesión (también las rechazadas), los logins (también los fallidos, con el usuario intentado) y las lecturas de `AUDITED_READS` (exportar IOCs, descargar evidencias, exportar o descargar registros). Cada acción va a su registro con `category_for` (`_CATEGORIES`): **usuarios** = login, logout, contraseñas y altas o cambios de usuarios; **administración** = configuración general, herramientas y diccionarios, VPS, dominios legítimos, catálogo de proveedores y clientes; **actividad** = el resto. **Al añadir un endpoint de configuración o de usuarios, añadirlo a `_CATEGORIES`.** `action` es el nombre de la función del endpoint (la UI le pone etiqueta en `features/audit/auditMeta.ts`, `ACTION_LABELS`: **al añadir un endpoint, añadir su etiqueta**). Nunca guarda el cuerpo; un endpoint añade datos con `audit.note(request, …)` (p. ej. los ids borrados en masa). `SKIPPED`: `/vps/check` (la UI lo llama cada minuto). Se guardan siempre.
  - **Acceso** (tabla `access_log`, `GET /audit/access`, `GET /audit/access/export`): una fila por petición a la API, como el `access.log` de Apache (IP, usuario o ninguno, método, ruta con query, versión HTTP, código, bytes, duración, referer y user-agent), también las de lectura y los 401. Filtros: usuario, `anonymous`, IP (prefijo), método, `status` (código o clase `4xx`), texto (ruta o user-agent) y fechas. La exportación es texto en formato *combined* de Apache con la duración en ms al final (`audit_service.apache_line`), hasta 100.000 líneas. Se borra lo que tenga más de `AppSettings.access_log_days` (30; tarea diaria `audit.purge_access_log` en beat).
  - **UI** (`features/audit/AuditPage.tsx`): entrada «Auditoría» en la cabecera, a la derecha de «Usuarios»; pestañas Actividad, Administración, Usuarios y Acceso (`?registro=`). Filtros en la URL: periodo (última hora, 24 h por defecto, 7 o 30 días, todo o personalizado en UTC; lo relativo se calcula al pedir), usuario, IP, texto y los de cada registro (acción y resultado; método y código). En Acceso, «Formato Apache» muestra las líneas tal cual y «Descargar .log» exporta lo filtrado. **«Descargar registros»** (cabecera de la página, `DownloadLogsDialog.tsx`, `GET /audit/download?log=&since=&until=`): un registro entero o un rango de fechas, o los cuatro en un ZIP (`all`), **sin los filtros de la vista ni límite de líneas**, en orden cronológico; acceso en formato de Apache y los demás en JSON Lines (`audit_service.event_line`). Se lee por lotes con paginación por `(at, id)` (`iter_log`) para no cargar todo en memoria; el ZIP se escribe en un temporal (`SpooledTemporaryFile`) y se envía por trozos. La descarga queda en el registro de administración (`download_audit_log`, en `AUDITED_READS`). Los antiguos `/users?seccion=auditoria` y `/settings?seccion=auditoria` redirigen a `/audit`.
- **Autoría** (`actor_id` + `actor_name`, el nombre en ese momento; `models/user.actor_fields`): en el historial del activo, las evidencias subidas y las ejecuciones manuales. Los servicios reciben `actor: User | None` (nulo = sistema: herramientas, planificador). En la UI, «· nombre» junto a la fecha.
- **Frontend:** `features/auth/AuthGate.tsx` (en `main.tsx`) pide `GET /auth/me` y muestra el login, el cambio obligatorio de contraseña o la app; un 401 de `request()` (evento `UNAUTHORIZED_EVENT`) vuelve al login. `useAuth()`/`useCan(perm)` (`authContext.ts`) ocultan lo que el usuario no puede hacer: alta rápida y «Nuevo activo», acciones en masa (casillas solo si puede alguna), menú de estado, cliente, naturaleza, notas y fecha en solo lectura (`readOnly` de `SearchableSelect`, `InlineNotes`, `InlineDateTime`), «+ Activo», «Ejecutar», periodicidad, «Buscar rutas», «Capturar», botones IOC, alta de clientes y proveedores, «Desactivar» del aviso de VPS caído. Configuración se ve en solo lectura sin `settings.manage` (`<fieldset disabled>`). **Usuarios** tiene página propia (`/users`, `UsersPage.tsx`, con `user.manage`), con entrada «Usuarios» en la cabecera junto a Configuración; **Auditoría** también (`/audit`, ver arriba). El antiguo `/settings?seccion=usuarios` redirige a `/users`. Menú de usuario en la cabecera (`UserMenu.tsx`): cambiar contraseña y cerrar sesión. Ocultar es comodidad: **la seguridad está en el backend**.
- **Visibilidad por cliente** (fase B, 2026-10-20; `core/scope.py`, migración `0028`): un lector o analista ve todos los clientes (`User.all_clients`, por defecto y en los usuarios que ya existían) o una selección (tabla `user_clients`); **«sin cliente» es una opción más de la selección** (`User.see_unassigned`). **Admins y masters ven siempre todo** (`permissions.sees_all_clients`). Un cliente nuevo no lo ve ningún restringido hasta que se le añade.
  - **Dónde se aplica:** `api/deps.ensure_visible`, en todos los routers con sesión, responde **404 (nunca 403)** si la ruta nombra un `client_id`, `asset_id`, `evidence_id`, `capture_id` o `ioc_id` que el usuario no ve; así cubre todo lo que cuelga de un activo sin tocar cada endpoint. Lo que no va en la ruta se filtra con `ClientScope` (dependencia `client_scope`; los servicios lo reciben con `FULL` por defecto, así que worker, planificador y tests ven todo): lista de activos y de clientes, ids de las acciones en masa (los no visibles salen en `missing`), cliente al dar de alta o cambiar (uno que no ve es «no existe»; sin ver «sin cliente», no puede dejar un activo sin cliente), dominio de una URL, webs ya registradas, dominio enlazado en las vías de takedown e IOCs.
  - **IOCs:** solo los que tienen algún avistamiento visible, y **solo esos avistamientos** (`ioc_service.restrict`, con `set_committed_value`: no toca la BD), también al exportar (el recuento de avistamientos cuenta solo los visibles). Los filtros por activo o cliente miran solo avistamientos visibles. Un restringido no puede marcar un IOC sin activo.
  - **Al añadir algo:** un parámetro de ruta con otro nombre que apunte a datos de un cliente se añade a `_SCOPED_PARAMS` y `_visible` de `api/deps.py`; una consulta nueva de activos que no venga de la ruta se filtra con `scope.where(...)`.
  - **UI:** «Sin cliente» (filtro de la barra lateral y opción de los selectores de cliente) solo si lo ve (`useAuth().seesUnassigned`); sin él, el alta exige cliente. En Usuarios (`/users`): «Ve todos los clientes» o la lista de clientes más «Activos sin cliente» (no aparece para admins y masters).
- **Tests:** `tests/test_auth.py` y `tests/test_scope.py` (API con `httpx.ASGITransport` y `get_db` sustituido por la BD de pruebas).

### Herramientas

- **Catálogo** en `backend/app/tools/`: cada herramienta es una subclase de `Tool` que declara:
  - `asset_types`: los tipos de activo a los que aplica.
  - `writes`: las propiedades del activo que puede modificar.
  - `default_config`: su configuración inicial.
  - `run(AssetSnapshot) -> ToolResult`: síncrono, se ejecuta en el worker y no toca la BD. Devuelve `changes` (propiedades a modificar) y `output` (resumen para la UI).
- **Configuración** (`tool_configs`, editable en Configuración → Herramientas): activa o no, disparadores (al registrar y al cambiar a ciertos estados), cada uno con su **modo**: «Una vez» o «Periódica · cada N» (`create_interval_hours` y `status_intervals`, estado → horas; ver «Periódicas por activo») y, en las que tocan al objetivo, «Salir por el VPS» (ver «Salida por el VPS»). No hay periodicidad global por herramienta. La ejecución manual está siempre disponible en el detalle del activo.
- **Subsección Herramientas de Configuración** (`features/tools/ToolsSection.tsx`, dentro de `/settings?seccion=herramientas`; ver «Configuración»): configuración de cada herramienta, con un buscador por nombre, descripción, clave o tipo de activo, sin tildes (`?q=`). El enlace de periodicidad de cada herramienta en el detalle del activo abre `settingsPath("herramientas", <nombre>)`.
- **Tarjetas del detalle del activo** (`AssetToolTile`): todas las de una fila tienen el mismo alto y la cabecera una estructura fija (nombre, ejecuciones, periodicidad y línea de salida, reservada aunque esté vacía), para que queden alineadas.
- **Ejecución** (`tool_runs`): siempre en Celery (`tools.run`, `workers/tool_runner.py`). Los disparadores se lanzan desde `asset_service` (alta y cambio de estado) mediante `tool_service.dispatch`. Lo periódico lo encola Celery Beat (servicio `beat`, tarea `tools.schedule_due` cada 5 min) a partir de las periódicas de cada activo.
- **Periódicas por activo** (`models/schedule.py`, tabla `asset_tool_schedules`, una fila por activo y herramienta; `services/schedule_service.py`; migración `0024`, que sustituyó a la periodicidad global por herramienta y al interruptor `periodic_disabled`; los activos que existían empezaron sin periódicas):
  - **Arranque:** un disparador en modo periódico ejecuta la herramienta y arranca (o sustituye) la periódica del activo (`source = trigger`, con el disparador que la arrancó en `trigger`: `create` o el estado). **El disparador más reciente sustituye al anterior.** La siguiente ejecución, dentro de un intervalo.
  - **Ajuste en el activo** (`PUT /assets/{id}/schedules/{tool}` `{mode: inherit|interval|off}`; selector «Periodicidad en este activo» de cada tarjeta de herramienta): cada N horas o desactivada (`source = asset`, `interval_hours` nulo = desactivada). **Tiene prioridad:** los disparadores no la tocan (su ejecución puntual sí se lanza). «Según configuración general» quita el ajuste. No aplica a herramientas solo manuales ni a Subdominios en URLs.
  - **Una vez en marcha no se apaga sola.** Se apaga a mano (botón «Apagar» de la tarjeta, `POST /assets/{id}/schedules/stop`, o «Apagar periódicas» en la lista), **al pasar a un estado de cierre** (Retirado o Descartado, `CLOSURE_STATUSES`) si el usuario acepta el aviso «¿Apagar las herramientas periódicas?» (también en el cambio de estado en masa, una vez para el lote), o por la **medida de seguridad: N días sin cambio de estado** (30 por defecto, configurable en Configuración → General, `AppSettings.schedule_inactivity_days`; desde el último cambio o desde que arrancó, lo más reciente; la aplica `schedule_due`). El siguiente cambio de estado reanuda las apagadas por inactividad. Las apagadas se reanudan con «Reanudar» en la tarjeta (`POST /assets/{id}/schedules/resume`) o en masa. Al apagar se cancelan sus ejecuciones periódicas pendientes. Motivo en `stopped_reason` (`manual`, `closure`, `inactivity`).
  - **Planificador** (`schedule_due`): encola las periódicas en marcha con `next_run_at` vencido y programa la siguiente. No lanza nada si el activo está descartado, la herramienta está inactiva o ya no aplica, hay una ejecución suya en cola o en curso, o saldría por la IP del servidor sin permiso (de la herramienta, `ToolConfig.allow_direct`, o el que se dio al arrancarla, `AssetToolSchedule.allow_direct`).
  - **En la UI:** cada tarjeta de herramienta del detalle muestra su periódica en la cabecera (verde en marcha, amarillo en pausa, apagada o desactivada) y debajo el selector, el origen («cada 6 horas · desde que pasó a Solicitado»), la próxima ejecución y «Apagar»/«Reanudar». Fijar un intervalo en una herramienta que toca al objetivo sin VPS pide permiso para salir por la IP del servidor.
- **Ejecuciones huérfanas** (`tools.reap_orphaned`, cada 10 min y al arrancar el worker; `tool_service.reap_orphaned_runs`): se cierran como fallidas las «en curso» que ningún worker está procesando (se pregunta a los workers con `inspect().active()`; si ninguno responde, no se tocan) y las «pendientes» de hace más de 12 h (`STALE_PENDING`, mensaje perdido en la cola). Si no, quedarían colgadas y `schedule_due` dejaría de programar esa herramienta en el activo. `tools.run` tiene un tope de 12 h (`RUN_TIME_LIMIT`).
- **Cambios de estado desde una herramienta:** una herramienta puede devolver `ToolResult.status_change` (estado y nota). El runner lo aplica, lo anota en el historial y lanza los disparadores de cambio de estado, igual que un cambio manual. Las propiedades de `Tool.unlogged` se actualizan sin anotarse en el registro de cambios (p. ej. la hora de la última comprobación).
- **Log de cambios** (`asset_property_changes`): cada propiedad que modifica una herramienta guarda el valor anterior, el nuevo, la herramienta y la ejecución. En la UI, la propiedad muestra el icono de la herramienta mientras conserve ese valor. La caja «Registro de cambios por herramientas» (`AssetChangeLog`) separa cada entrada con una línea sutil y la muestra en líneas: fecha y herramienta, campo, valor anterior → nuevo (en listas, el número de elementos) y, en listas, lo añadido (verde) y lo quitado (rojo), que se sacan del resumen del diff. Un valor vacío (`null`, p. ej. la primera vez que se rellena) se muestra como la etiqueta «VACÍO», no como «—».
- **Herramientas disponibles:**
  - **En URLs** (`tools/domains.target_host`): WHOIS, DNS, Hosting y Webs trabajan sobre el **host** de la URL (WHOIS sube solo al dominio registrado); Subdominios, sobre su **dominio registrado** (`registrable_domain`). Webs captura la propia URL.
  - `whois`, WHOIS (RDAP), para dominios y URLs: rellena `whois_created_at` y `registrar` y guarda además expiración, estado y nameservers en la ejecución. Usa el bootstrap RDAP de IANA y, para subdominios, sube al dominio registrado.
    - También rellena el **operador del registro del TLD** (`registry_name`, `registry_url`) a partir del RDAP de IANA (`rdap.tld_registry`, con caché por TLD).
    - IANA **no publica contactos de abuso de los registros**: solo el administrativo y el técnico, a menudo personas. El RDAP del dominio tampoco los da, así que no se usan.
    - En TLD sin RDAP de dominios (`.es`, `.pt`…) la ejecución no falla: guarda al menos el registro y anota el motivo.
  - `subdomains`, Subdominios (CT), para dominios y URLs: descubrimiento pasivo con Certificate Transparency. Usa crt.sh (con reintentos) y, si falla, la API pública de Cert Spotter, que sin clave admite unas 10 peticiones por hora y de la que solo se leen 5 páginas. Rellena `subdomain_count` y `subdomains`.
    - **En URLs solo se lanza a mano** (`Tool.manual_only_types`; `Tool.manual_only_for(tipo)` y `dispatch`/`schedule_due` lo respetan; en el detalle, «Solo a mano»): el dominio de una URL suele ser una plataforma legítima con miles de subdominios.
    - **Límite** (`max_subdomains`, 500 por defecto, de 10 a 5.000): se cuentan todos, pero solo se guardan los primeros.
    - **Dominios legítimos** (ver «Dominios legítimos»): nunca se consultan ni ellos ni sus subdominios (`in_domains`); la ejecución termina sin cambios y con el motivo. Vale también para activos de tipo dominio.
  - `hosting`, Hosting (IP/ASN), para dominios, URLs e IPs: resuelve A/AAAA, obtiene el ASN con el DNS de Team Cymru y la red y el contacto de abuso con RDAP del RIR (bootstrap de IANA). La organización es el `registrant` de tipo organización, nunca un *maintainer* de RIPE (`…-MNT`, que RDAP da en bloques sin objeto de organización, típico en IPv6); si no hay, se toma del nombre del AS (`as_org`: «RaiolaNetworks - Raiola Networks S.L., ES» → «Raiola Networks S.L.»). Marca como CDN los ASN de `tools/providers.py`. Analiza como máximo 8 IPs.
  - `dns`, Registros DNS, para dominios y URLs: usa dnspython contra los resolvers de `DNS_RESOLVERS` (por defecto 1.1.1.1 y 8.8.8.8, nunca el de la red local). NXDOMAIN no es un error: deja `dns_records = {}`. Si un tipo falla (timeout, SERVFAIL), conserva su valor anterior.
  - `web`, Webs y capturas, para dominios y URLs: ver «Capturas web» más abajo. Se lanza a mano y tiene el parámetro `max_hosts` (50 por defecto).
  - `liveness`, «¿Sigue en línea?», para dominios y URLs: por defecto, al registrar (una vez) y al pasar a «Solicitado» (periódica cada 6 h). Comprueba:
    - **DNS:** NXDOMAIN o sin IPs.
    - **Estado RDAP del dominio registrado:** `client hold`, `server hold`, `redemption period`, `pending delete` o `inactive`; reutiliza `whois.fetch_domain`.
    - **HTTP:** en el contenedor aislado (`POST /check` del lanzador, sin captura). Cuenta como fuera de línea si no responde, si responde con 4xx/5xx o si muestra una página de cuenta suspendida.
  - **URLs con una IP como host** (`tools/domains.is_ip`): no se consulta DNS ni RDAP (resolver la IP como nombre daría NXDOMAIN); decide solo el HTTP. Una IPv6 sin respuesta queda como `unknown` y no como `offline`, porque el sandbox no tiene IPv6 y no se distingue «caída» de «inalcanzable desde aquí». El lanzador (`valid_url_host`) y el runner (`_url_host_ok`) aceptan IPs literales como host de una URL; el lanzador rechaza las no públicas.
  - Escribe `liveness_state` (`online` | `offline` | `unknown`), `liveness_reason` y `liveness_checked_at`.
  - **No decide cambios de estado** (2026-12-21): cada ejecución correcta es una **observación** con sus señales (`tools/liveness.SIGNALS` y `signals(output)`: resultado, clase y código HTTP, DNS, suspensión RDAP, página de suspendido), y las **reglas del ciclo de vida** (ver «Reglas del ciclo de vida») deciden qué sugerir o aplicar. `signals` lee también las ejecuciones anteriores al cambio (deduce `reachable` y `suspended`). Ya no tiene `auto_status`.
  - **En la UI:** la lista tiene la columna «En línea» tras «Estado» (`LivenessCell`: punto de color, rojo = en línea y verde = fuera de línea, y la etiqueta; motivo y hora en el tooltip; ordenable); y en «Detalles» está el campo «En línea» («No se pudo comprobar» si es `unknown`; «Sin comprobar» si nunca se ha comprobado).
  - **Criterios en la app:** `Tool.criteria` (lista de textos, `ToolRead.criteria`) se muestra plegado como «Criterios» en la tarjeta de la herramienta en Configuración → Herramientas. Si cambia la lógica de `liveness` o sus señales, actualizarlos.
  - **Vigilar los retirados:** para que la regla de reactivación se cumpla hay que configurar en Configuración → Herramientas el disparador «al pasar a Retirado» en modo periódico; la medida de seguridad de N días sin cambio de estado se mantiene (decidido el 2026-10-16), así que la vigilancia dura como mucho esos días (Configuración → General) y después se reanuda a mano.
- **Reglas del ciclo de vida** (2026-12-21; `models/lifecycle_rule.py`, tabla `lifecycle_rules`, migración `0034`; `services/lifecycle_service.py`; API `/lifecycle`; Configuración → **Ciclo de vida**, `features/lifecycle/LifecycleSection.tsx`). **Las crea, edita, ordena, desactiva y borra el administrador** (`settings.manage`); **ninguna está fija en el código**, tampoco la de reactivación (decisión del usuario). La `0034` creó como datos las dos que antes estaban en el código: «Vuelve tras retirada» (Retirado + en línea → Reactivado, aplicar) y «Posible caída» (Confirmado, Solicitado o Reactivado + fuera de línea → Retirado; aplicar si `auto_status` era 1, si no, sugerir), y quitó `auto_status`.
  - **Una regla:** estados de origen, estado de destino, acción (`suggest` | `apply`), condiciones sobre las señales de «¿Sigue en línea?» («la señal está entre estos valores», combinadas con `all` | `any`), `consecutive` (en las últimas N comprobaciones seguidas), `previous` (todas en la comprobación anterior a esas: «pasa de 2xx a 4xx») y `min_days_in_status` (lleva al menos N días en el estado; siempre se suma). Hace falta al menos una condición o un tiempo. Validación en `schemas/lifecycle.py` (la misma en `lifecycleMeta.ruleError`).
  - **Evaluación** (`lifecycle_service.match`): las reglas activas del estado actual, por `position`; **manda la primera que se cumple**. Para la racha **solo cuentan las comprobaciones que empezaron después del último cambio de estado**: así no salta con datos de antes y una comprobación en curso cuando el analista cambia el estado no decide nada (sustituye a la antigua comprobación del runner para `liveness`). La comprobación anterior (`previous`) sí puede ser de antes.
  - **Cuándo:** tras cada comprobación correcta de «¿Sigue en línea?» (runner, `lifecycle_service.evaluate`); cada 15 min las reglas con tiempo (`lifecycle.evaluate_due` en beat); y al guardar reglas se recalculan las sugerencias en el worker (`lifecycle.refresh`), **sin aplicar nada**: los cambios automáticos esperan a la siguiente comprobación o pasada.
  - **Aplicar:** cambia el estado con la nota «Automático (regla «…»): motivo» y lanza los disparadores del nuevo estado como un cambio manual, **sin permiso** para salir por la IP del servidor.
  - **Sugerir:** se guarda en el activo (`status_suggestion`, `_reason`, `_rule_id`, `_rule` con el nombre de ese momento y `_at`; van en `AssetRead`). Se borra al cambiar de estado (manual, en masa, por herramienta o por regla), cuando ya no se cumple ninguna regla o al borrar la regla. En el detalle, recuadro encima del diagrama del ciclo de vida («Posible caída» si sugiere «Retirado»; si no, «Sugerencia: pasar a «X»», con la regla, el motivo y la hora) con el botón «Marcar como X». En la lista, «Posible caída» en verde (fila verde) o «Sugiere X» en azul (fila azul), con la regla y el motivo en el tooltip; manda sobre la marca roja de reactivado.
  - **UI de Configuración:** una tarjeta por regla con el resumen en frases, subir/bajar, activar, editar y eliminar (con confirmación). El editor avisa si «¿Sigue en línea?» está inactiva o no se lanza al entrar en algún estado de origen (`ruleWarnings`).
  - **Tests:** `tests/test_lifecycle.py`.
  - **Cambios de estado que devuelve una herramienta** (`ToolResult.status_change`): el mecanismo sigue (hoy ninguna lo usa); el runner (`_apply_status_change`) solo lo aplica si el activo sigue en el estado con el que la herramienta lo decidió.
  - `dirbuster`, Descubrimiento de rutas, para dominios y URLs: prueba rutas de un diccionario sobre una web ya identificada. **Solo manual** (`Tool.manual_only`: ni disparadores ni periódica; `tool_service.dispatch`/`schedule_due` la ignoran). **No es una herramienta general del activo** (no sale en el grid de «Herramientas»): se lanza **por web** con el botón «Buscar rutas» de cada web de la caja «Webs» (en un dominio con muchas webs no tendría sentido recorrerlas todas a la vez). En dominios, cada web identificada (host alcanzable de la herramienta «web») tiene su botón; en URLs, la web es la propia URL y se recorre su host y el directorio de la ruta. El sondeo lo hace el contenedor aislado (lanzador `POST /dirb`, runner en modo `--dirb`): peticiones HTTP sin navegador, sin seguir redirecciones, con concurrencia y ritmo limitados, detección de 404 blando comparando con una ruta aleatoria y anti-SSRF (solo IPs públicas). Parámetros (`settings_schema`): `max_requests` (500), `concurrency` (8), `timeout_ms` (8000).
    - **Diccionario** (`tool_wordlists`, una fila por herramienta): una ruta por línea; se edita en Configuración → Herramientas subiendo un `.txt` que **reemplaza** el anterior (`GET`/`PUT /tools/{key}/wordlist`, multipart; se ignoran líneas vacías y comentarios `#`; máx. 1 MB / 10.000 rutas). La migración `0017` siembra un diccionario básico. El worker lo pasa a la herramienta en `params["paths"]` (declarado con `Tool.needs_wordlist`).
    - **Resultados:** cada ruta que responde se guarda como una fila de `web_captures` con `path` no nulo (y `content_length`, `content_type`): son **«webs nuevas»** que aparecen **anidadas bajo su host** en la caja «Webs» (sublista «Rutas descubiertas»). No crea IOCs ni activos. El resumen de la ejecución destaca posibles paneles y archivos (`.zip`, `.sql`…).
    - **Captura bajo demanda:** cada ruta descubierta tiene un botón «Capturar» que relanza `dirbuster` con `params["capture_url"]`: una captura completa de esa URL (pantallazo, análisis de phishing y TLS, reutilizando el lanzador `POST /capture`, que ahora acepta también una URL), guardada como `web_capture` de esa `(host, path)`.
  - `download`, Contenido descargable, **solo para URLs**: si la URL sirve un fichero, el contenedor aislado (lanzador `POST /download {target, max_bytes, proxy?}`, runner en modo `--download`) lo descarga con `urllib` (sin navegador), siguiendo redirecciones con el anti-SSRF en cada salto, y devuelve nombre (Content-Disposition o la ruta), **tipo real por la firma de sus bytes** (`_sniff`: PE, ELF, Mach-O, DEX, PDF, OLE2, RTF, RAR, 7z, GZIP, CAB, LNK, ISO, DMG, imágenes, SVG, scripts; en los ZIP mira las entradas para distinguir APK, Office, JAR e IPA y si llevan `vbaProject.bin`), el tipo que declara el servidor, tamaño y SHA-256, SHA-1 y MD5. **Nunca abre ni ejecuta nada.** Las páginas web (HTML sin `attachment`) y las respuestas vacías no cuentan como fichero; un 4xx/5xx o un fallo de red es un resultado, no un error de la ejecución. Por defecto, al registrar (una vez); admite «Salir por el VPS».
    - **Google Drive y Dropbox:** el enlace se convierte en el de descarga directa (`/file/d/<id>` → `uc?export=download&id=`; `dl=0` → `dl=1`) y, en Drive, se sigue una vez el formulario «no se puede analizar en busca de virus» (`download-form`).
    - **Tamaño máximo** (`max_mb`, 25 por defecto, de 1 a 100; el lanzador admite hasta 100 MB): si lo supera, se informa del tipo y del tamaño declarado, pero no hay hash ni evidencia (sin el fichero completo el hash no sirve).
    - **Transporte:** el fichero vuelve en base64 dentro de la línea JSON de stdout del contenedor; el lanzador le pone un log propio de 300 MB (`DOWNLOAD_LOG`) para que la rotación de logs del daemon no lo corte. El worker no lo abre: lo guarda como evidencia (`ToolResult.files`, ver «Evidencias») y el SHA-256 sale en «IOCs propuestos».
    - **De dominio a URL:** las herramientas de URL (esta y las que vengan) no se lanzan sobre las webs de un dominio. Para analizar a fondo una web de un dominio, se da de alta como activo URL con el botón «+ Activo» de la caja «Webs» (ver «Capturas web»).
  - `platform`, Detección de plataforma, **para URLs y dominios, sin red** (`tools/platforms.py`; por defecto, al registrar): rellena «Plataforma» a partir del host de la URL (no mira la ruta) o del dominio: un dominio como `banco.netlify.app` es un sitio alojado en la plataforma.
    - **Fuentes, en este orden:** los `host_suffixes` de los proveedores activos del catálogo (el worker los pasa en `params["platform_catalog"]`, `Tool.needs_platform_catalog`) y, si ninguno coincide, la lista integrada `KNOWN_PLATFORMS` (Google Drive, Firebase, GitHub Pages, Netlify, Telegram…; solo identifica el servicio, no tiene canales). El catálogo manda para que el nombre coincida con el proveedor de las vías. Dentro de cada fuente gana el sufijo más largo (`sites.google.com` antes que `google.com`).
    - **Nunca pisa** una plataforma ya puesta (a mano o por una ejecución anterior): si detecta otra, lo dice en la salida. Las URLs con IP como host no tienen plataforma. En el detalle, «Plataforma» lleva la marca de la herramienta.
- **Parámetros de ejecución** (`ToolRun.params`, JSONB): los pasa la ejecución manual (`POST /assets/{id}/tools/{key}/runs` con cuerpo `{params}`). `tool_service.run_manually` los valida por herramienta (`_resolve_run_params`): en `dirbuster`, los host elegidos deben ser webs identificadas; en URLs el objetivo es la propia URL. `Tool.run(asset, settings, params)` los recibe ya resueltos.
- **Parámetros por herramienta:** `Tool.settings_schema` (`ToolSetting`: clave, etiqueta, valor por defecto, mínimo y máximo) y `ToolConfig.settings`. Se editan en Configuración → Herramientas y llegan a `Tool.run(asset, settings)` ya validados.
- **Dominios legítimos** (`models/legit_domain.py`, tabla `legit_domains`: dominio y nota opcional; `services/legit_domain_service.py`; API `GET`/`POST /legit-domains` y `DELETE /legit-domains/{dominio}`): lista **común a varias herramientas** de plataformas y servicios conocidos (Google, Microsoft, GitHub, Netlify…). Cada entrada cubre también sus subdominios. Se gestiona en su propia subsección de Configuración, «Dominios legítimos» (no dentro de una herramienta, para que se entienda que es compartida): explica qué es, lista **«Dónde se usa»** a partir de las herramientas que la declaran y permite añadir (con nota), buscar y quitar. El alta normaliza el dominio (admite defanged y `*.`). La migración `0020` la siembra con 37 plataformas y absorbe la antigua lista `excluded_domains` de Subdominios. No afecta a los activos ni impide registrar uno de esos dominios.
  - **Herramientas que la usan:** declaran `Tool.needs_legit_domains` y `Tool.legit_domains_usage` (texto que se muestra en su tarjeta de Configuración → Herramientas, con enlace a la subsección, y en «Dónde se usa»). El worker les pasa la lista en `params["legit_domains"]`. Hoy: Subdominios (no los consulta) y Webs y capturas (resumen de la ejecución sin hermanos legítimos).
  - **Certificado TLS:** los dominios hermanos se filtran **al leer** (`legit_domain_service.filter_tls`, en los endpoints de capturas y en los IOCs propuestos), así que los cambios en la lista valen también para las capturas antiguas. Los legítimos pasan a `legit_sans`; si el propio host es legítimo (`legit_host`, p. ej. drive.google.com), el certificado es de la plataforma y **todos** sus hermanos se ocultan. En la UI van plegados aparte («N dominios hermanos ocultos…», con enlace a la lista) y nunca se proponen como IOC.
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
    - los dominios hermanos del certificado TLS;
    - el SHA-256 de «Contenido descargable» en «Detalles» de una URL.
    
    En ningún sitio más, por decisión deliberada: se irá ampliando poco a poco. Si ya está marcado, muestra su TLP.
  - Botón «IOCs» de la cabecera del detalle (`AssetIocsButton`, destacado en azul primario, con el número de marcados y, en amarillo, el de propuestos; siempre visible): abre una ventana con dos listas, **Marcados** (en cuántos otros activos aparece cada uno y desmarcar; sin alta manual) y **Propuestos** (ver abajo). Sustituye a la antigua caja «IOCs» y al botón «IOCs propuestos» (2026-12-21).
  - Página `/iocs` (`IocsPage`): lista virtualizada con filtros en la URL; cada IOC se edita en un diálogo con sus avistamientos.
- **IOCs propuestos** (`services/ioc_suggestion_service.py`, `GET /assets/{id}/ioc-suggestions`, lista «Propuestos» de la ventana del botón «IOCs» de la cabecera del detalle, `AssetIocsButton`): lo que han encontrado las herramientas y aún no está marcado en el activo. **Las herramientas no crean IOCs: los proponen y el analista los acepta**, uno a uno o todos (`POST …/ioc-suggestions/accept`, con `items` o sin él). Se calculan al consultarse, con el mismo contexto que los botones «IOC»:
  - DNS: IPs de los registros A y AAAA;
  - Web (última captura de cada web y ruta): URL raíz del dominio, indicadores de kit, destinos de los datos y dominios hermanos del certificado;
  - Dirbuster: archivos (posibles kits) y paneles;
  - Contenido descargable: el SHA-256 de cada fichero distinto que ha servido la URL (últimas 20 ejecuciones).

  No se proponen los dominios de terceros a los que llama la página (casi siempre CDNs y servicios legítimos). Al aceptar, el servidor recalcula las propuestas y marca solo las que coinciden: el avistamiento guarda la herramienta (`source`) y la ejecución (`tool_run_id`) de origen, que el cliente no puede fijar. Se marcan con el TLP por defecto de la configuración general (`AppSettings.ioc_default_tlp`, AMBER si no se cambia); lo mismo los marcados con el botón «IOC» (`IocCreate.tlp` vacío).
- **Exportación** (`services/ioc_export.py`, `GET /iocs/export?format=csv|stix|misp&max_tlp=…` con los filtros de la lista; `GET /iocs/export/summary` dice cuántos saldrían; botón «Exportar» de `/iocs`, `IocExportDialog`):
  - **Qué sale:** solo los IOCs compartibles y con TLP hasta `max_tlp` (`clear`, `green` o `amber`, por defecto `amber`); **TLP:RED nunca**. No salen las notas ni los activos o clientes en que se vieron: son datos internos.
  - **CSV:** `type, value, tlp, confidence, tags, first_seen, last_seen, sightings`, con BOM para Excel. Los valores que empiezan por `=`, `@`, `+` o `-` se prefijan con `'` (inyección de fórmulas: vienen de webs maliciosas), salvo los números con signo (teléfonos, chats de Telegram).
  - **STIX 2.1** (librería `stix2`, para OpenCTI): por IOC, el observable, un `indicator` con su patrón, un `observed-data` (primera y última vez, número de avistamientos) y la relación `based-on`; marcas TLP 1.0 de STIX (CLEAR → WHITE), confianza 15/50/85 e identidad «TakedownHQ». IDs deterministas: reimportar actualiza en vez de duplicar. Telegram, carteras, teléfonos y «otro» no tienen objeto en STIX y solo salen en CSV y MISP. Comprobado contra los esquemas JSON oficiales de OASIS.
  - **MISP:** evento JSON de importación sin publicar y con distribución «solo tu organización», con el TLP más restrictivo de sus atributos; un atributo por IOC (`domain`, `url`, `ip-dst`, `email`, `sha256`, `phone-number` y `text` para el resto), con etiqueta `tlp:…` y las del IOC. UUID de atributo determinista. Comprobado con PyMISP.
- **Pendiente** (`docs/PLAN.md`, 2.2): envío directo a MISP/OpenCTI (con URL y clave en `.env`) y exportar una selección (hoy, los filtros).

### Capturas web

- **URLs:** `web` captura la propia URL (lanzador `POST /capture {target}`) y la guarda como la web del host de la URL (`path` nulo), con su análisis de phishing y TLS. La caja «Webs» la muestra como web principal (con la URL completa como título) y anida debajo las rutas de «dirbuster»; hasta la primera captura, el host sale solo con sus rutas. En «IOCs propuestos», su URL final sale como «URL final de la URL».
- **Hosts y visitas:** la herramienta `web` revisa el dominio más los subdominios que ya tenga el activo; no lanza la de subdominios y, si no hay lista, revisa solo el dominio. Para cada host prueba `https://host/` y, si falla, `http://host/`, siguiendo redirecciones. No recorre directorios.
- **Aislamiento:** cada visita se hace en un **contenedor efímero** que se crea y se destruye por host.
  - **Lanzador** (`capture/launcher`, servicio `capture-launcher`): es el único con el socket de Docker. Expone `POST /capture {host|target}`, `POST /check {target}` (host o URL http(s) sin credenciales; comprobación ligera con `--light`, sin captura de pantalla, para «¿Sigue en línea?»), `POST /dirb`, `POST /download` (solo URLs; ver `download` en «Herramientas») y la gestión del túnel al VPS (ver «Salida por el VPS»), y crea siempre el mismo contenedor con una configuración endurecida y fija: usuario sin privilegios, sistema de archivos de solo lectura, `cap_drop ALL`, `no-new-privileges` y límites de memoria, CPU y procesos.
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
  - **En la UI** (`TlsCertificate`, en cada host de «Webs»): el emisor, «emitido hace N días» (ayuda a fechar la campaña), los dominios hermanos destacados (cada uno con botón IOC y «+ Activo», que lo da de alta con el mismo cliente), los hermanos legítimos plegados aparte (ver «Dominios legítimos») y los SAN y la huella, plegados. Nada se crea solo.
- **Alta de una web como activo URL** (`RegisterUrl` de `WebsCard.tsx`): en dominios, cada web con respuesta y cada ruta descubierta, y en URLs, cada ruta descubierta (nunca la propia URL del activo), llevan un botón «+ Activo» que la da de alta como activo de tipo URL, con el mismo cliente y una nota con su origen, usando la URL que se visitó (`requested_url`: `https://host/` o la de la ruta). Si ya está registrada, «Ver activo URL» (`GET /assets/{id}/web-assets`, `asset_service.web_url_assets`: las URLs visitadas del activo que ya son activos URL, la del mismo cliente si hay varias). Así se le aplican las herramientas propias de las URLs (p. ej. «Contenido descargable»).
- **Rutas descubiertas** (`web_captures.path` no nulo): las que encuentra la herramienta `dirbuster` (ver «Herramientas»). `GET /assets/{id}/discovered-routes` las da agrupables por host; la caja «Webs» las muestra anidadas bajo cada host (en URLs, el host sale solo con sus rutas). `hosts_summary` y `latest_for_host`→`latest_for(host, path)` tratan la raíz (`path` nulo) y las rutas por separado.
- **Mejoras pendientes:** runtime gVisor para los contenedores de captura en producción.

### Salida por el VPS

Para no revelar la IP del servidor al operador, las herramientas que **tocan al objetivo** (`web`, `liveness`, `dirbuster`, `download`; `Tool.supports_vps`) pueden salir por un **VPS propio (WireGuard o SSH) o un proxy SOCKS5**. Se activa **por herramienta** con el interruptor «Salir por el VPS» de su configuración en Configuración → Herramientas (`ToolConfig.use_vps`) y vale para todas sus ejecuciones (manuales, por disparador y periódicas). Las demás (WHOIS, DNS, Hosting, Subdominios) consultan servicios públicos, no al objetivo, y salen siempre directas.

- **Un solo VPS** (`models/vps.VpsConnection`, tabla `vps_connection`, una fila) con uno de tres **métodos** (`protocol`; sin migración: la columna ya existía). Cambiar de método reemplaza el anterior.
  - **`wireguard`:** se pega el **fichero de wg-quick** completo (`[Interface]` + un `[Peer]`); `vps_service.parse_wireguard` lo valida y lo traduce a las variables del proveedor `custom` de gluetun (si el endpoint es un nombre, se resuelve en el backend). `config` = el fichero.
  - **`ssh`** (`parse_ssh`): host, puerto (22), usuario, **clave privada sin frase de paso** (OpenSSH o PEM; Ed25519, RSA ≥ 2048 o ECDSA; se normaliza a OpenSSH; la frase de paso se detecta antes de cargarla, `_has_passphrase`, porque sin `bcrypt` cryptography no la distingue de un tipo no admitido) y **claves públicas del servidor** (`parse_host_keys`: admite `ssh-keyscan`, known_hosts o `ssh_host_*_key.pub`; obligatorias, sin TOFU). `config` = JSON.
  - **`socks5`** (`parse_socks5`): host, puerto (1080) y usuario y contraseña opcionales (los dos o ninguno; ASCII imprimible sin espacios ni `@ : # \`, porque van a la línea de Privoxy). `config` = JSON. **No cifra** entre el servidor y el proxy: la UI lo avisa.
  - `build_config(protocol, …)` valida y da el texto a guardar; `load(conn)` lo descifra y lo vuelve a validar. Host: nombre DNS con punto o IP, el mismo criterio que el lanzador.
  - **UI** (`VpsSection.tsx`, textos en `features/tools/vpsMethods.ts`): los tres métodos como tarjetas con cómo funciona, pros y contras (selector en el formulario; plegados en «Métodos de salida: cuál elegir» con el VPS ya guardado) y un formulario por método. El resumen de SSH muestra la clave pública del cliente (con copiar) y las huellas SHA256 de las del servidor, como `ssh-keygen -l`.
  - **Documentación en la app** (`features/tools/VpsDocs.tsx`): una tarjeta propia, «Cómo funciona la salida por el VPS», debajo de la de configuración (en `SettingsPage`, fuera del `fieldset` de solo lectura para que las pestañas funcionen siempre), con o sin VPS guardado. Primero la descripción general (por qué y cómo sale una visita, qué pasa si la salida cae); después **una pestaña por método** (`SectionTab`; abre en la del método configurado, marcada «en uso») con su diagrama, «Quién ve qué», «Cómo prepararlo» y «Si «Probar conexión» falla»; al final, una comparación. Los diagramas (`FlowDiagram`) son HTML sobre una rejilla: cajas de igual ancho (`1fr`) y alto, flechas de ancho fijo con la etiqueta encima, y las zonas («Tu servidor») como una llave con su nombre arriba y una franja discontinua detrás, para que el texto no deforme las cajas; debajo de `md`, una columna. Tramos: dentro del servidor o por Internet, cifrado, en claro o sin salida. **Si cambia cómo funciona la salida, actualizarla.**
- **Secreto:** la config nunca sale por la API; `GET /vps` da un resumen sin secretos (nombre, método, endpoint; WireGuard: direcciones y clave pública del servidor; SSH: usuario, clave pública del cliente y huellas de las del servidor; SOCKS5: usuario y si hay autenticación). **Se guarda cifrada** con Fernet (`app/core/secrets.py`, prefijo `enc:v1:`) con la clave `SECRETS_ENCRYPTION_KEY` de `.env`, que nunca va a la BD (varias separadas por comas para rotarla: cifra con la primera). Sin clave no se guarda (error claro, nunca en claro). Si la clave falta o cambió, `GET /vps` responde 503 y las herramientas que salen por el VPS fallan (fail-closed); se arregla poniendo la clave buena o volviendo a guardar la config. Una config en claro de antes del cifrado se cifra al arrancar el backend (`vps_service.encrypt_legacy`). **La clave hay que guardarla con los backups de la BD:** sin ella, lo cifrado no se recupera.
- **API** (`/vps`): `GET`, `PUT` (`{name, protocol, config | host, port, username, password, private_key, host_key}`, reemplaza), `DELETE` (borra y retira el túnel), `POST /vps/check` (¿disponible? la misma comprobación que hace el worker antes de ejecutar: levanta el túnel si hace falta y comprueba que está sano) y `POST /vps/test` (además, la IP de salida). **UI:** subsección «VPS de salida» de Configuración (`features/tools/VpsSection.tsx`), con un punto verde en la pestaña si está configurado.
- **Marca de salida en el detalle del activo** (`features/tools/VpsMark.tsx`): las herramientas que tocan al objetivo muestran siempre por dónde salen, en su tarjeta y junto a «Buscar rutas» de la caja Webs (`DirbusterVpsContext`):
  - «Salida directa» (neutra): no usa el VPS; enlaza a su configuración.
  - «VPS» verde: disponible. «VPS · no disponible» roja: la ejecución fallaría (motivo en el tooltip). Gris mientras se comprueba. Enlazan a la subsección del VPS.
  - La disponibilidad se pide (`POST /vps/check`) al abrir el activo y cada minuto, solo si alguna de sus herramientas sale por el VPS.
  - **Bloqueo:** si una herramienta sale por el VPS y no está disponible, se deshabilitan «Ejecutar», «Buscar rutas» y «Capturar». Las que salen directas nunca se bloquean por el estado del VPS (tampoco en el worker).
  - **Aviso de salida directa** (`features/tools/DirectEgressProvider.tsx` + `DirectEgressContext` de `directEgress.ts`, montado en el detalle del activo): **cada vez** que se pulsa «Ejecutar» (en las herramientas que tocan al objetivo), «Buscar rutas» o «Capturar» y la herramienta sale directa (marca «Salida directa»), un diálogo pide confirmar que se va a salir por la IP del servidor. Indica la herramienta, el objetivo (defanged) y el motivo: no hay VPS configurado (`GET /vps`, enlace a configurarlo) o la herramienta no tiene «Salir por el VPS» (enlace a su configuración). «Cancelar» (con el foco) o Escape no lanzan nada; no hay «no volver a preguntar». El proveedor está montado una vez en `App.tsx` y lee la configuración de herramientas y del VPS en el momento de preguntar.
  - **Nada que toque al objetivo sale solo por la IP del servidor sin permiso expreso** (`tool_service.auto_allowed`, en `dispatch` y `schedule_due`): una herramienta con `supports_vps` que no sale por el VPS solo se lanza automáticamente si tiene el permiso de su configuración (**`ToolConfig.allow_direct`**, «Permitir ejecuciones automáticas por la IP del servidor» en Configuración → Herramientas, desactivado por defecto; migración `0021`) o el del usuario para esa acción (`?allow_direct=true` en `POST /assets` y `POST /assets/{id}/status`). Si sale por el VPS no necesita permiso: si el VPS cae, la ejecución falla en el worker. Los cambios de estado que aplica una regla del ciclo de vida nunca llevan permiso.
  - **Bloqueo general de la salida directa** (`AppSettings.allow_direct_egress`, Configuración → General, activado por defecto): desactivado, las herramientas con `supports_vps` que no salen por el VPS **no se ejecutan de ninguna forma**, tengan o no permiso propio. En el backend: `run_manually` y fijar un intervalo en el activo (`tool_service.ensure_direct_allowed`) responden 409; `dispatch` y `schedule_due` no las lanzan (`auto_allowed(..., direct_egress)`); y el worker (`tool_runner.execute`) hace fallar la ejecución antes de tocar la red, también las que ya estaban en cola (mensaje `DIRECT_EGRESS_BLOCKED`). En la UI: la salida es `"direct_blocked"` (`vpsStatus.ts`), la marca dice «Salida directa · bloqueada» en rojo, «Ejecutar», «Buscar rutas» y «Capturar» se deshabilitan (`vpsBlocked`), `confirm` muestra un diálogo «Salida por la IP del servidor desactivada» que solo deja cerrar, el alta y el cambio de estado no preguntan (esas herramientas no se lanzan) y Configuración → Herramientas sustituye el permiso de ejecuciones automáticas por el aviso del bloqueo.
  - **Alta y cambio de estado** (`DirectEgressContext.createAsset` / `changeStatus`, usados por el alta rápida, el alta completa, los «+ Activo» de dominios, el formulario y el menú de estado y la sugerencia de estado): si la acción lanzaría solas herramientas que tocan al objetivo sin VPS ni permiso propio (`autoDirectTools`, el mismo criterio que el backend), un diálogo las lista y ofrece cancelar, hacer la acción **sin ellas** (se pueden lanzar luego a mano, con su aviso) o hacerla **y salir por la IP del servidor**. Nunca llamar a `assetsApi.create`/`changeStatus` directamente desde la UI.
  - **VPS caído o desconfigurado** (`features/tools/VpsDownBanner.tsx`, bajo la cabecera en toda la app): si alguna herramienta activa sale por el VPS y este no está configurado (`GET /vps`) o no está disponible (`POST /vps/check`, cada minuto), un aviso lo explica (sus ejecuciones fallarán, nunca salen por la IP del servidor) y deja elegir **desactivarlas** (`enabled = false`, se reactivan en Configuración → Herramientas) o **mantenerlas**. «Mantener» no vuelve a avisar del mismo problema en esa pestaña (`sessionStorage`) hasta que el VPS se recupere.
- **Túnel:** lo gestiona el lanzador bajo demanda (`POST /vps/ensure {env}`): crea el contenedor `takedownhq-vps`, primero en `takedownhq-sandbox` (salida a Internet) y luego en `takedownhq-egress`, y espera a que su healthcheck diga que está sano. Si ya está sano con la misma config (hash en una etiqueta), no hace nada; si cambió o está caído, lo rehace. `GET /vps/status` dice si está sano; `POST /vps/down` lo retira. Al parar el lanzador se retira (si no, `docker compose down` no podría borrar las redes).
  - **Imagen según las variables** (`_vps_spec`): las de gluetun (`VPN_*`, `WIREGUARD_*`) → gluetun con `NET_ADMIN` y `/dev/net/tun`; `TDHQ_MODE=ssh|socks5` (+ `GW_HOST`, `GW_PORT`, `GW_USER`, `GW_PASSWORD`, `SSH_PRIVATE_KEY_B64`, `SSH_KNOWN_HOSTS_B64`; `vps_service._tunnel_env`) → la **pasarela** `takedownhq-vps-gateway` sin privilegios (`GATEWAY_HARDENING`: `cap_drop ALL`, solo lectura, `init`). El lanzador valida cada variable (`_gateway_error`) y la pasarela otra vez. El hash de la etiqueta incluye la imagen, así que cambiar de método la rehace.
  - **Pasarela** (`capture/gateway`, servicio de solo construcción `vps-gateway`): Alpine con OpenSSH y Privoxy. Privoxy escucha en `:8888` y reenvía **todo** a un SOCKS5 (`forward-socks5`, que pasa el nombre: el DNS se resuelve en el otro extremo): el de `ssh -D 127.0.0.1:1080` al VPS (se reconecta solo; `StrictHostKeyChecking=yes` con `HostKeyAlias`, solo clave, sin agente) o el proxy SOCKS5. Antes va `forward / 127.0.0.1:9`: si Privoxy descartara la regla del SOCKS5, no queda salida directa (sin ella, una línea rota salía directa: comprobado). `gateway.sh` valida carácter a carácter (`only`; `grep` dejaba pasar saltos de línea). El healthcheck (`health.sh`) hace una petición HTTPS real por el proxy y, si falla, dice la causa (no se llega al host, credenciales, clave del servidor distinta, clave rechazada…); el lanzador muestra esa línea (`_vps_logs`).
- **Fail-closed** (`workers/tool_runner.execute`):
  - Antes de ejecutar, `vps_service.ensure_tunnel`; si no hay VPS o el túnel no está sano, la ejecución **falla** sin tocar el activo. Nunca sale por la IP del servidor.
  - Los contenedores de captura van en `takedownhq-egress` (**interna**, sin Internet) con el proxy `http://takedownhq-vps:8888`. El lanzador solo admite ese proxy y la red la decide él según haya proxy o no.
  - Al acabar se vuelve a comprobar el túnel: si cayó a mitad, los resultados se **descartan** y la ejecución falla (si no, «no responde» marcaría webs caídas o sugeriría «Retirado» por un fallo nuestro).
  - La ejecución anota `output.vps` con el nombre del VPS.
- **Runner con proxy:** no resuelve DNS en local (sería una fuga al resolver del servidor); el anti-SSRF se limita a bloquear IPs literales no públicas y nombres locales. WebRTC va forzado por el proxy.
- **Recomendado en el VPS:** firewall que impida reenviar el tráfico del túnel a redes privadas y a `169.254.0.0/16` (metadatos del proveedor): un nombre que resuelva a una IP privada no se puede bloquear en el contenedor sin resolverlo.
- **Recomendado con SSH:** usuario dedicado y la clave en `authorized_keys` con `restrict,port-forwarding` (solo reenvío, sin terminal).
- **Pendiente:** registrar la IP de salida en cada ejecución o captura; conectores de proveedores concretos.

### Configuración

- **Página `/settings`** (`features/settings/SettingsPage.tsx`, «Configuración» en el menú de arriba): cinco subsecciones en pestañas, en la URL (`?seccion=herramientas|ciclo|vps|legitimos`; sin parámetro, General). Los enlaces se construyen con `settingsPath(sección, búsqueda?)` de `features/settings/settingsLinks.ts`; nunca a mano. `/tools` (la antigua página de herramientas) redirige a la subsección equivalente.
  - **General** (`GeneralSection.tsx`): lo que es de la aplicación y no de una herramienta concreta.
  - **Herramientas** (`features/tools/ToolsSection.tsx`), **Ciclo de vida** (`features/lifecycle/LifecycleSection.tsx`, ver «Reglas del ciclo de vida»), **VPS de salida** (`VpsSection`) y **Dominios legítimos** (`LegitDomainsSection`).
- **Configuración general** (`models/app_settings.py`, tabla `app_settings`, una sola fila; migración `0025`; `services/settings_service.py`; API `GET`/`PUT /settings`; esquema con los límites en `schemas/app_settings.py`, los mismos en la UI). Si la fila no existe, se crea con los valores por defecto (los que antes estaban fijos en el código). Los servicios la leen en cada uso, así que un cambio vale desde la siguiente petición o pasada del planificador:
  - `schedule_inactivity_days` (30, de 1 a 365): medida de seguridad de las periódicas (`schedule_service.stop_inactive`).
  - `recent_registration_days` (90, de 1 a 3.650): aviso «registro reciente» de las vías de takedown (`takedown_service.routes_for`; sin BD, en los tests del motor, `RECENT_DAYS`).
  - `evidence_max_mb` (50, de 1 a 500): tamaño máximo de cada evidencia, también en la subida en masa (`evidence_service.create_evidence`). La UI lo lee con `useAppSettings`.
  - `ioc_default_tlp` (`amber`): TLP de los IOCs nuevos que no indican uno (`ioc_service.mark`).
  - `access_log_days` (30, de 1 a 365): días que se guarda el registro de acceso (`audit.purge_access_log`).
  - `allow_direct_egress` (`true`; migración `0032`): «Permitir salir por la IP del servidor». Desactivado, nada que toque al objetivo sale directo; ver «Bloqueo general de la salida directa» en la sección del VPS. En `PUT /settings` también es `true` si no se envía.
- **Para añadir un valor general:** columna en `AppSettings` con su `server_default` y migración, campo con límites en `AppSettingsUpdate`, tipo en `types/settings.ts`, campo en `GeneralSection` y leerlo con `settings_service` donde se use. Lo que sea de una herramienta concreta va en su `settings_schema`, no aquí.

### Proveedores y vías de takedown

- **Catálogo de proveedores** (`models/provider.py`, `/providers` en la API y en la UI):
  - **Datos:** nombre, `kinds` (registrar, registry, hosting, cdn, dns, mail, platform, blocklist), `asset_types` (vacío = todos), `channels` (`{kind: email|form|phone|web, value, label, preferred}`), notas y si está activo.
  - **Reglas para reconocerlo** (`match_rules`): `iana_ids`, `asns`, `ns_suffixes`, `mx_suffixes`, `host_suffixes` (dominios del servicio, para URLs, perfiles y correos), `platforms` (nombre en el campo «Plataforma» del activo) y `tlds`.
  - **Mantenimiento:** el catálogo se construye a mano, desde `/providers` o con los botones «Añadir al catálogo» de «Proveedores por completar» (caja «Takedown» del detalle). Las herramientas nunca escriben en él. En el entorno de desarrollo se vació (2026-10-08) para crearlo poco a poco. Ojo: la migración `0008` sigue precargando 30 proveedores conocidos (con canales públicos y estables) en una base de datos nueva.
  - Desactivar un proveedor (`active = false`) lo saca de las vías sin borrarlo.
- **Naturaleza del activo** (`nature`, opcional, la fija el analista para cualquier tipo):
  - `malicious_registration`: primero el registrador.
  - `compromised`: primero CDN y hosting; el registrador, al final.
  - `platform_abuse`: primero el servicio o plataforma.
  - Nunca se deduce: si el analista no la fija, es indeterminada (registrador primero y CDN/hosting justo detrás). La antigüedad WHOIS solo se muestra como aviso («registro reciente», 90 días o menos por defecto; configurable en Configuración → General, `AppSettings.recent_registration_days`) y no cambia el orden.
- **Motor de vías** (`services/takedown_service.py`, `GET /assets/{id}/takedown-routes`): se calcula al consultarse y no se guarda. No sale a Internet: solo lee las propiedades que ya dejaron las herramientas (WHOIS → registrador; DNS → NS y MX; Hosting → IPs, ASN y CDN), la naturaleza y el catálogo. La UI lo vuelve a pedir al abrir el detalle y cada vez que cambia el activo. Son recomendaciones ordenadas, cada una con su motivo, notas, canales (primero los del catálogo y luego los de RDAP) y el proveedor reconocido (`provider_id`).
  - **Una vía por proveedor del catálogo** (`_merge_same_provider`): si el mismo proveedor aparece en varias vías (p. ej. Raiola como hosting y como DNS, o Cloudflare como registrador, CDN y DNS), se fusionan en la más prioritaria, que suma los canales y notas y lista los otros servicios en `also_kinds` (en la UI, «+ Proveedor DNS»).
  - **Origen de cada vía** (`found_by`): herramienta con la que se identificó (registrador → `whois`; DNS y correo → `dns`; CDN, hosting y plataforma por ASN → `hosting`) o `catalog` si sale solo del catálogo (registro del TLD, plataforma del activo, listas de bloqueo). Las vías fusionadas suman sus orígenes. En la UI, junto al proveedor, con el icono de la herramienta.
  - **En dominios se proponen siempre** el registrador, el hosting (o CDN / plataforma por ASN) y el proveedor DNS en cuanto la herramienta identifica quién es, tengan canal o no (`_DOMAIN_CORE_KINDS`); si no tienen canal, la UI lo avisa. Si coinciden en proveedor, se fusionan.
  - **El resto de vías solo se proponen si tienen canal de reporte** del propio proveedor, del catálogo o de las herramientas (`_has_report_channel`). No cuentan la queja ante ICANN (escalado) ni la ficha del TLD en IANA (informativa). Los proveedores identificados sin canal van aparte en `without_channel`: la UI los lista plegados en «Proveedores por completar» con los botones para darlos de alta en el catálogo. La sugerencia de registrar el dominio de una URL (`suggest_domain`) se mantiene.
  - **Dominio:** CDN, registrador, hosting o plataforma (por ASN), DNS y correo de terceros (por NS/MX), registro del TLD (por catálogo e IANA) y escalado a ICANN.
  - **Dominio alojado en una plataforma** (`_domain_platform_routes`): si el dominio tiene «Plataforma» o es de un proveedor del catálogo (`host_suffixes`) o de una plataforma conocida (`KNOWN_PLATFORMS`), la vía de la plataforma va **la primera** (prioridad 0), con su propuesta de alta si no está en el catálogo; el resto de vías del dominio se mantienen detrás.
  - **Registro del TLD:**
    - Se nombra por su operador (`registry_name`, p. ej. «Red.es»).
    - La ficha de IANA y la web del operador van como canales **informativos** (`TakedownChannel.informational`, discretos en la UI), que no cuentan para proponer la vía.
    - Su canal de abuso solo puede venir del catálogo. La propuesta de alta lleva el nombre del operador, la regla del TLD y su web en las notas; con un alta por TLD queda resuelto para todos sus dominios.
  - **IP:** CDN y hosting, a partir de la herramienta Hosting, que también aplica a IPs.
  - **URL:** la plataforma, si el host está en el catálogo. Si la URL tiene «Plataforma» o su host es de una plataforma conocida (`KNOWN_PLATFORMS`) que no está en el catálogo, también sale la vía de plataforma, con la propuesta de alta con el dominio del servicio (`_platform_suffixes`: `drive.google.com`, no `google.com`), y **no se propone registrar el dominio** de una plataforma conocida (sería dar de alta google.com). Además, las vías de dominio **con los datos propios de la URL** (registrador, hosting, CDN, DNS…, `_domain_routes` con el host) en cuanto alguna herramienta de dominio los haya dejado; mandan sobre los del activo dominio. Sin datos propios, las vías del dominio cuando está registrado como activo (`via_asset_*`) o la sugerencia de registrarlo (`suggest_domain`, con botón en la UI). En URLs también se proponen siempre registrador, hosting y DNS aunque no tengan canal, y `missing_tools` indica las herramientas de dominio que faltan (en URLs con IP, solo Hosting).
  - **RRSS, apps, teléfonos, anuncios, correos y otros:** la plataforma por nombre o por dominio. Si no está en el catálogo, la vía pide añadirla. En correos se usa el dominio de la dirección como en las URLs.
  - **Listas de bloqueo:** las del catálogo aplicables al tipo, siempre en paralelo.
- **Proveedores descubiertos** (`suggest_provider` en cada vía): si una vía apunta a un proveedor que no está en el catálogo, lleva una propuesta de alta (`ProviderCreate`) con el nombre, el tipo, la regla para reconocerlo y los canales conocidos: ASN y abuso RDAP para CDN y hosting; IANA ID, email y teléfono de abuso para el registrador; sufijo de NS o MX para DNS y correo; TLD para el registro; nombre y dominio para plataformas. Solo se propone si hay una regla con la que reconocerlo, salvo los registradores, que se proponen aunque no tengan IANA ID ni canal: el catálogo los reconoce por IANA ID o, si no, por nombre equivalente (`Catalog.by_registrar`, con `name_key`), y el canal se completa después. En la UI sale el botón «Añadir al catálogo» en «Proveedores por completar», que abre el formulario de proveedor rellenado; al guardarlo se recalculan las vías.
  - **Proveedor equivalente ya en el catálogo** (`suggest_existing_provider_id`): si el nombre descubierto equivale al de un proveedor del catálogo (`name_key`: sin forma jurídica ni sufijos como «-MNT», y de un dominio su etiqueta principal; «Raiola Networks S.L.», «RAIOLANETWORKS-MNT» y «raiolanetworks.es» → `raiolanetworks`), el botón principal es «Añadir a <proveedor>». Abre su ficha con los tipos, reglas y canales descubiertos ya añadidos (`mergeProvider` en `types/providers.ts`), y «Crear nuevo» queda como alternativa.
  - En el formulario de proveedor, las reglas se separan por línea, coma o espacio (salvo las plataformas, que admiten espacios).
- `tools/providers.py` solo guarda los ASN de CDN que usa la herramienta Hosting (las herramientas no acceden a la BD) y los canales de escalado (ICANN, ficha del TLD en IANA).

### Casos de takedown (2026-12-10, etapa 1a del plan; rehecho el 2026-12-21)

- **Un caso = una petición a una vía** (decisión del 2026-12-21): el caso lleva la vía (copia de la vía al abrirlo, porque el motor de vías no guarda nada: tipo, proveedor, motivo y `provider_id` si está en el catálogo), el canal, el asunto, el texto, la referencia del proveedor, el **estado** con `sent_at`, el correo enviado (`email_evidence_id`), sus evidencias y su cronología. **Un solo estado** (`status`, como texto; decisión del 2026-12-21, migración `0035`, que sustituyó al par abierto/cerrado + estado de la petición): **Pendiente de enviar** (`pending`), **Enviado** (`sent`), **Resuelto con éxito** (`succeeded`) y **Resuelto sin éxito** (`failed`; rechazado, sin respuesta o vía abandonada). Abiertos son los dos primeros (`OPEN_STATUSES`); resolverlo fija `closed_at` y volver a abrirlo lo borra. No hay «cerrar» ni «reabrir» aparte: se cambia el estado. Las transiciones son libres; pasar a pendiente borra `sent_at`, y pasar a enviado o resuelto lo fija si no lo tenía. Un activo tiene **varios casos, abiertos a la vez** si se pide a varias vías en paralelo, numerados dentro del activo (`number`: 1, 2, 3…, único con `asset_id`, no se reutiliza).
- **Modelo** (`models/takedown_case.py`, migraciones `0029`, `0031`, `0033` y `0035`): `takedown_cases` y `takedown_case_events` (cronología: alta, cambio de estado, respuesta del proveedor, nota; con autor y fecha editable). La `0033` convirtió cada solicitud anterior en un caso (la primera ocupó el caso que ya había; las demás, casos nuevos del mismo activo), movió sus eventos, pasó a cada caso las evidencias que tenía adjuntas (el «Correo enviado · …», como su correo) y borró `takedown_requests` y `takedown_request_events`; los casos sin solicitudes quedaron sin vía (columnas de la vía nulas). No se puede deshacer.
- **Servicio y API** (`services/case_service.py`, `api/v1/endpoints/cases.py`): bajo `/assets/{id}/cases[/{case_id}]` (el caso se busca dentro del activo de la ruta, que da la visibilidad: de otro activo, 404) y la lista `/cases`. Permiso `asset.write`. Lo que cambia un caso devuelve el caso entero. Solo se borran los pendientes de enviar. La lista filtra por `status` o por `open` (abiertos / resueltos). `q` de la lista escapa `%` y `_`.
- **Envío manual** (decisión del 2026-12-10): la app no envía nada; el analista prepara la petición y la registra como enviada («Registrar como enviado» al abrir el caso, el selector de estado o arrastrando el correo enviado).
- **Abrir un caso** (`features/cases/CaseDialog.tsx`, «Nuevo caso» o «Abrir caso» de una vía): vía (las del motor o «Otra vía, a mano», con tipo y proveedor), «Para» (tipo de canal y valor, **rellenado con el canal conocido de la vía**, el preferido primero; si conoce varios, salen debajo), asunto, texto, referencia y evidencias. Se guarda como pendiente de enviar o registrado como enviado.
- **Correo enviado** (`DropZones.tsx`, `EmailDropZone`): zona propia, **distinta de anexar una evidencia**. Se arrastra el `.eml` y `POST /assets/{id}/cases/parse-email` (`services/email_parse.py`, solo la librería `email` estándar; no guarda nada ni abre adjuntos) devuelve destinatarios, asunto, texto (el HTML pasado a texto), fecha y el SHA-256 de cada adjunto. Al abrir un caso rellena Para, asunto, texto y fecha de envío, **elige la vía cuyo canal es uno de los destinatarios** y el correo se guarda como evidencia del caso («Correo enviado · <asunto>») y como su correo. En un caso ya abierto que no tiene correo, arrastrarlo lo guarda en el caso y, si estaba pendiente de enviar, lo registra como enviado con la fecha del correo (rellena el canal, el asunto y, si estaba vacío, el texto). Los `.msg` de Outlook no se leen (se avisa).
- **Evidencias del caso:** al abrirlo, ficheros nuevos (cada uno con su título) y ficheros del activo marcados; se suben primero como del activo y pasan al caso al crearlo (`evidence_ids` y `email_evidence_id` de `TakedownCaseCreate`), así que si la creación falla no se vuelven a subir al reintentar. Después, «Anexar evidencia» dentro del caso (`CaseEvidence`): subida con `case_id` o `POST …/cases/{case_id}/evidence/attach` para los del activo. Lo que ya es de otro caso no se anexa (422).
- **Nada cambia el estado del activo solo.** Cada caso enviado sugiere «Solicitado» (`TakedownCaseRead.status_suggestion`) si se envió después del último cambio de estado del activo y este está en detectado, confirmado, reactivado o rechazado; la caja lo muestra una vez y el botón aplica el cambio de estado normal (con sus preguntas). «Retirado» y el resto los sugieren las reglas del ciclo de vida.
- **Al cerrar un activo** (Retirado o Descartado) desde el detalle, después de la pregunta de las periódicas, si tiene casos abiertos se pregunta si resolverlos también, todos a la vez (`DirectEgressProvider`): con éxito si pasó a Retirado y sin éxito si se descartó (`caseResolution`), con una nota en cada caso. En el cambio de estado en masa no se pregunta.
- **UI, caja «Takedown»** del detalle del activo (`features/cases/TakedownCard.tsx`, debajo de «Detalles»; sustituye a las antiguas «Casos» y «Vías de takedown», decidido el 2026-12-21). En la cabecera, cuántos casos abiertos y resueltos y **«Nuevo caso»**; debajo, el contexto de las vías (naturaleza, antigüedad, si resuelve, CDN) y la sugerencia de «Solicitado». Después:
  - **Casos abiertos** (lo principal, arriba): todos los abiertos, con vía o sin ella. Una fila por caso (`CaseItem.tsx`) con barra azul a la izquierda, número, tipo de vía, proveedor, referencia, fecha y, a la derecha, **el estado siempre a la vista** con su color (amarillo pendiente, azul enviado, verde con éxito, rojo sin éxito; `CASE_STATUS_META`), que con permiso es un selector y se cambia desde la propia fila. Al pulsar la fila se despliega: canal, fechas y autor, borrar (solo pendientes de enviar), referencia, correo enviado (o su zona), asunto y texto, evidencias con «Anexar evidencia», notas y cronología con «Añadir respuesta o nota». Al llegar con `?case=<id>` (desde la pestaña «Casos») se despliega ese caso; uno recién abierto, también.
  - **Vías:** **todas, siempre** (decidido el 2026-12-21; sin las que sugieren registrar un dominio), en el orden recomendado (la primera, «Recomendada»), con su motivo, sus canales, sus casos («Caso 3 · enviado», con el color de su estado; si está abierto, despliega el caso arriba; los resueltos, más apagados) y **«Abrir caso»**. Abrir un caso desde una vía no la quita de la lista: se puede pedir otra vez a la misma vía. Una vía y sus casos se relacionan por proveedor del catálogo o, si no lo tiene, por tipo y nombre (`routeKey`, `caseRouteKey`). «Nuevo caso» propone por defecto la primera vía sin caso abierto.
  - Plegados, con menos protagonismo: **Resueltos**; **Proveedores por completar** (mantenimiento del catálogo, no vías a las que pedir: herramientas que faltan, proveedores descubiertos que no están en el catálogo con «Añadir al catálogo» o «Añadir a <proveedor>», los identificados sin canal y el dominio de una URL por registrar como activo); y **Ficheros del activo sin caso**.
- **Pestaña «Casos»** (`features/cases/CasesPage.tsx`): abiertos por defecto, filtros en la URL (`?status=`: abiertos, resueltos, cada uno de los cuatro estados o todos; cliente; búsqueda). Columnas: ID y valor del activo, cliente, caso, estado, vía, referencia, estado del activo y última actividad. Cada fila abre el activo con ese caso desplegado.

### Decisiones de diseño (2026-10-15)

Criterios acordados con el usuario. El detalle está en cada sección; no cambiarlos sin hablarlo.

- **Seguridad operativa: nada toca al objetivo por la IP del servidor sin permiso expreso.** Toda acción manual que saldría por ella pide confirmación cada vez (sin «no volver a preguntar»); el alta y el cambio de estado preguntan por las herramientas automáticas que saldrían por ella; las automáticas solo se lanzan con permiso de la herramienta (`allow_direct`, desactivado por defecto) o el dado al arrancarlas. El administrador puede prohibir del todo la salida directa (`AppSettings.allow_direct_egress`), y entonces ningún permiso vale. Si el VPS cae, las ejecuciones fallan (fail-closed) y se avisa para desactivar las herramientas. *Por qué:* revelar la IP del servidor al operador del sitio alerta al atacante y expone la infraestructura.
- **Periódicas por activo, no globales.** Las arranca un disparador en modo periódico (el más reciente sustituye al anterior) o se fijan en el activo, y **lo fijado en el activo tiene prioridad**. **Una vez en marcha no se apagan solas**: a mano, al cerrar el activo (Retirado o Descartado, preguntando) o por la medida de seguridad de **N días sin cambio de estado** (30 por defecto, configurable en Configuración → General; se reanudan con el siguiente cambio). Al migrar, los activos existentes **empezaron sin periódicas**. *Por qué:* cada activo necesita un seguimiento distinto según su ciclo de vida, y una periódica olvidada no debe seguir tocando al objetivo para siempre.
- **Las URLs tienen los mismos datos que un dominio.** Las herramientas de dominio se ejecutan sobre la URL y guardan los datos en ella (no se leen del activo dominio): WHOIS, DNS y hosting sobre el host; Subdominios sobre el dominio registrado; la captura, sobre la propia URL. Las vías de takedown de una URL usan sus propios datos. *Por qué:* el dominio de una URL suele ser una plataforma legítima (google.com) que no se quiere como activo.
- **Subdominios en URLs, solo a mano y con límite**, y nunca sobre los **dominios legítimos**. La lista de dominios legítimos es **común** y tiene su propia subsección en Configuración («Dominios legítimos»), con «Dónde se usa» (no está dentro de una herramienta, para que se entienda que es compartida). Se filtra al leer, así que vale también para lo ya capturado.
- **Las herramientas proponen y el analista decide**: no crean IOCs ni activos solas. **Los cambios de estado los deciden las reglas del ciclo de vida que configura el administrador** (2026-12-21; sustituye a `auto_status` y a la reactivación fija del 2026-10-16): ninguna regla está en el código y cada una dice si sugiere o aplica. La lista marca los activos reactivados hasta que cambian de estado.
- **Borrado solo en masa y con confirmación escrita** («ELIMINAR»). Borra en cascada y los IOCs que se quedan sin avistamientos. No hay borrado por activo.
- **ID visible incremental e inmutable** (`#12`), garantizado en la base de datos (identidad `GENERATED ALWAYS` + trigger), que nunca se reutiliza.
- **Lista de activos:** casillas de selección en la primera columna y el ID en la segunda; orden en el servidor por cualquier columna (flechas siempre visibles, apagadas, y encendida la del orden activo); anchos ajustados al contenido y el espacio sobrante a la derecha; marca de periódicas siempre visible (muy tenue si no hay; círculo verde relleno si hay en marcha).
- **Detalle del activo:** **el estado se cambia en el diagrama del ciclo de vida** (2026-12-10; ya no hay caja «Cambiar estado» y la cabecera ocupa todo el ancho). Con permiso `asset.write`, al pasar el cursor (o el foco) por un estado no activo se dibuja una flecha animada desde el actual hasta él, y al pulsarlo se abre una ventana de confirmación con el cambio, una nota opcional, «Cancelar» y «Cambiar estado» (`StatusChangeDialog`), que usa el cambio de estado común (`DirectEgressContext.changeStatus`), con sus preguntas. La sugerencia de las reglas del ciclo de vida va en la misma caja, encima del diagrama y el historial de estados va a la derecha del ciclo de vida, más estrecho (300 px) y del mismo alto, con scroll propio, y «Detalles» ocupa todo el ancho debajo (2026-12-10). En URLs, «Redirección: Sí/No» y, solo si redirige, la cadena y la URL final.
- **Usuarios y roles (2026-10-20):** usuarios locales, sin MFA de momento. Roles lector (solo lee y exporta IOCs), analista (activos, herramientas, IOCs, alta y edición de proveedores; sin configuración ni borrados), admin (además clientes, borrar activos e IOCs, proveedores, configuración y usuarios) y master. **Un admin crea admins pero no masters; un master crea masters y admins.** Borrar IOCs: admin y master por defecto; un analista solo si se le da el permiso. Auditoría de todas las acciones y autor en el historial. Login por usuario (no email). Visibilidad por usuario: todos los clientes o una selección, en la que «sin cliente» es una opción más; admins y masters ven siempre todo; lo que no se ve responde 404. *Por qué:* despliegue compartido entre analistas de distintos clientes.
- **Registro de cambios por herramientas:** cada entrada en líneas (fecha y herramienta, campo, recuento anterior → nuevo, añadidos en verde y quitados en rojo) y los vacíos como «VACÍO», no «—».

### Pendiente

**Plan en curso:** [docs/PLAN.md](docs/PLAN.md) → «Plan en curso» (etapas 0 a 4, con las decisiones del 2026-12-10). El resto de pendientes, en [todo.md](todo.md). Lo que sigue es el detalle de algunos de ellos.

- **Usuarios, más adelante:** MFA, SSO/LDAP, tokens de API para integraciones, limpieza periódica de sesiones caducadas (hoy se borran al hacer login) y retención de los registros de auditoría (el de acceso ya se limpia).

- **Errores abiertos de la revisión del 2026-10-20.** Al arreglar uno, quitarlo de aquí.
  - **IPv6 en el sandbox:** la red `takedownhq-sandbox` no tiene IPv6, así que los dominios que solo tienen AAAA no se alcanzan y `liveness` los daría por «La web no responde». (Las URLs con una IPv6 como host ya quedan como «No se pudo comprobar».) Arreglarlo pasa por habilitar IPv6 en la red y añadir `ip6tables` al cortafuegos.
  - **Bajos:** `settings_service.get()` hace commit dentro de otras transacciones mientras no existe la fila; el lanzador no responde a un cuerpo JSON que no es un objeto; el contexto por defecto de `DirectEgressContext` confirma sin preguntar; `q` no escapa `%`/`_`; el cierre de huérfanas asume un solo worker; «Sin comprobar» y «Sin comprobar nunca».
- **Tests que faltan:** `capture/` (runner, lanzador y cortafuegos) y el frontend no tienen tests; tampoco la decisión de `liveness.run`.
- **Herramientas para URLs:** pasaron al plan en curso (etapa 0 y etapa 2 de [docs/PLAN.md](docs/PLAN.md)). Lo que queda de `download` (WeTransfer, descargas por JavaScript, probar Google Drive con un enlace real) está en [todo.md](todo.md).
- **Hosting:** la organización de algunos bloques IPv6 de RIPE sale como *maintainer* con el prefijo delante (`MNT-GOOG-PROD`), que el filtro de `…-MNT` no reconoce; aparece como un hosting distinto en las vías (visto en `drive.google.com`).
- **Plan de trabajo de herramientas e IOCs:** [docs/PLAN.md](docs/PLAN.md) (comprobación de vida, abuso del registro del TLD, IOCs con exportación a MISP/OpenCTI, análisis de formularios, TLS, reputación, dirbuster, dominios parecidos e infraestructura relacionada).
- **Vías de takedown, mejoras detectadas:**
  - Si un registrador está en el catálogo solo por nombre y WHOIS descubre su IANA ID, ofrecer añadirlo a su ficha.
  - En el motor de vías, agrupar por ASN (y no por nombre) las IPs sin proveedor en el catálogo.
  - Revisar la lógica para el resto de tipos de activo (URL, RRSS, apps…): de momento solo se ha afinado para dominios.
  - Decidir si la migración `0008` debe dejar el catálogo vacío en instalaciones nuevas.
- **Vías de takedown, fase 4 (casos):** el modelo y el registro manual están hechos (1a); faltan plantillas, ayudas al envío y seguimiento (1b–1d en [docs/PLAN.md](docs/PLAN.md)).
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
├── docker-compose.yml         # Desarrollo (Vite, recarga en caliente)
├── docker-compose.prod.yml    # Producción, encima del anterior (COMPOSE_FILE en .env)
├── .env.example
├── README.md
├── CHANGELOG.md               # Cambios por versión y «Al actualizar»
├── CLAUDE.md
├── SECURITY.md              # Cómo informar de vulnerabilidades
├── LICENSE-MIT / LICENSE-APACHE  # Doble licencia MIT o Apache-2.0
├── .github/workflows/ci.yml   # CI: Ruff, Alembic, pytest, Oxlint, typecheck y build
├── docs/
│   ├── LogoTakedownHQ.png     # Logo original (PNG transparente, 2400×1792)
│   ├── captura-*.png          # Capturas del README (datos ficticios; rehacerlas si cambia la UI)
│   ├── INSTALACION.md         # Instalación en un servidor y operación
│   ├── PLAN.md                # Plan de trabajo de herramientas e IOCs
│   ├── ARQUITECTURA.md        # Servicios, redes, flujos y seguridad
│   ├── HERRAMIENTAS.md        # Catálogo de herramientas
│   ├── API.md                 # Índice de endpoints
│   └── MODELO-DATOS.md        # Tablas, relaciones y enums
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py        # current_user y require(Perm)
│   │   │   └── v1/
│   │   │       ├── endpoints/ # Un router por área (asset_bulk.py va antes que assets.py)
│   │   │       └── router.py
│   │   ├── core/
│   │   │   ├── audit.py       # Middleware del registro de auditoría
│   │   │   ├── config.py
│   │   │   ├── database.py
│   │   │   ├── permissions.py # Roles → permisos
│   │   │   ├── secrets.py     # Cifrado Fernet de secretos en la BD
│   │   │   └── security.py    # Contraseñas (argon2id) y tokens de sesión
│   │   ├── models/            # Modelos ORM SQLAlchemy
│   │   ├── schemas/           # Esquemas de validación Pydantic
│   │   ├── services/          # Lógica de negocio
│   │   ├── tools/             # Catálogo de herramientas (sin BD; no importa de services)
│   │   ├── workers/           # Celery: tareas, runner de herramientas y planificador
│   │   ├── cli.py             # ensure-master y reset-password
│   │   └── main.py
│   ├── alembic/
│   ├── tests/                 # pytest (BD propia <POSTGRES_DB>_test)
│   ├── Dockerfile
│   ├── ruff.toml
│   ├── requirements.in        # Dependencias directas (editar aquí)
│   └── requirements.txt       # Lock generado con uv pip compile (no editar a mano)
├── capture/
│   ├── launcher/app.py        # Lanzador: único con el socket de Docker; túnel al VPS
│   ├── gateway/               # Pasarela de salida por SSH o SOCKS5 (Privoxy + OpenSSH)
│   ├── runner/capture.py      # Imagen de captura (Chromium + Playwright): visita, dirb, descarga
│   ├── firewall/firewall.sh   # iptables del sandbox (solo IPs públicas)
│   └── ruff.toml              # Extiende backend/ruff.toml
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
    ├── Dockerfile             # Etapas: dev (Vite), build y prod (nginx)
    ├── nginx/                 # Configuración del nginx de producción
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
   - Tipografía principal: sans-serif del sistema para la UI y monospace dedicada para hashes, logs, timestamps y rutas (`JetBrains Mono`). El nombre de la app va en Bebas Neue (`.brand-wordmark`).
   - **Estética común a todos los proyectos** (decidido el 2026-12-10): la de [IntelChecker](https://github.com/jodarb/IntelChecker), que es la de referencia. Misma paleta (pizarra azulada, primario azul `hsl(221 83% 53%)`), nombre en Bebas Neue a dos tonos (`.brand-ink` + `.brand-steel`, azul acero) con el lema en versalitas espaciadas (`.brand-tagline`), menú secundario a la derecha de la cabecera con botones fantasma (solo icono hasta `xl`), usuario con el rol debajo, y las áreas de trabajo como pestañas bajo la cabecera (`.workspace-tab`: subrayado grueso y tinte azul acero en la activa). Si se cambia algo de esto, cambiarlo también en IntelChecker.

   - **Logo:** el original está en `docs/LogoTakedownHQ.png` (fondo transparente, sirve en claro y oscuro). De él salen, recortados al contenido y centrados en un cuadrado, `frontend/public/logo.png` (256 px; en la cabecera se muestra a 56 px de alto, 80 px desde `sm`), `favicon.png` (64 px) y `apple-touch-icon.png` (180 px). Si cambia el original, hay que regenerarlos.

2. **Componentes UI (shadcn/ui):**
   - Utilizar únicamente componentes atómicos en `src/components/ui`.
   - **Desacoplamiento estructural:** No hay layout global compartido (sidebars, headers, navegación). Cada herramienta define el suyo en `App.tsx` según su caso de uso (lienzos a pantalla completa para grafos, paneles divididos para triage o vistas modulares). Los componentes de `components/common/` no deben asumir un layout concreto.

3. **Formatos de Datos Técnicos:**
   - Fechas y timestamps siempre en formato UTC o ISO 8601 explícito.
   - Textos técnicos (dominios, URLs, IPs, registros DNS, hashes SHA256) deben usar clase `font-mono text-xs` o `text-sm`.
   - Los dominios y URLs maliciosos se muestran **defanged** por defecto (`hxxps://ejemplo[.]com`) y nunca como enlaces clicables, salvo acción explícita del usuario.

---

## Convenciones de Desarrollo

### Versiones y CHANGELOG
- Versionado semántico con etiquetas `vX.Y.Z`. Cada cambio visible para quien usa o instala la app se anota en `CHANGELOG.md`, en «Sin publicar», en la misma sesión en que se hace; si exige algo a mano al actualizar (variables de `.env`, el proxy, pasos de migración), va en «Al actualizar».

### Despliegue
- **Dos modos:** `docker-compose.yml` es el de desarrollo; `docker-compose.prod.yml` se aplica encima en producción (con `!reset`/`!override`, Compose 2.24+): frontend compilado con nginx (`frontend/nginx/`), backend sin `--reload` y con `BACKEND_WORKERS` procesos, código dentro de las imágenes, `restart: unless-stopped` y solo la web publicada (`FRONTEND_BIND`, `127.0.0.1` por defecto). Al añadir un servicio, revisar los dos ficheros.
- **Puertos:** Postgres y Redis se publican solo en `127.0.0.1` (en producción, nada). Las variables de puerto de `.env` llevan solo el número.

### Integración continua
- **GitHub Actions** (`.github/workflows/ci.yml`), en cada push a `main` y en cada pull request, con los mismos comandos que en local: backend (Ruff sobre `backend` y `capture`, `alembic upgrade head` + `alembic check` y `pytest`, con un PostgreSQL 16 como servicio) frontend (`npm ci`, Oxlint, typecheck y build) y despliegue (los dos compose válidos y la imagen `prod` del frontend). Acciones fijadas por hash de commit, con la versión en un comentario. Si el CI falla, se arregla antes de seguir.

### Backend (FastAPI / Python)
- **Lint:** Ruff, con la configuración en `backend/ruff.toml` (`capture/ruff.toml` la extiende) y la versión fijada en `requirements.in` (las reglas por defecto cambian entre versiones). `docker compose exec backend ruff check app tests` debe pasar limpio. Código a 100 columnas; solo se avisa a partir de 120. Las excepciones intencionadas llevan `# noqa: REGLA` con el motivo. No se usa `ruff format` (reformatearía buena parte del código).
- **Tests** en `backend/tests` (pytest + pytest-asyncio, `asyncio_mode = auto`): `docker compose exec backend pytest`. Cubren la lógica sin red: motor de vías de takedown, normalización de activos e IOCs, parser de WireGuard y métodos SSH y SOCKS5 del VPS, detección de cambios de capturas y cierre de ejecuciones huérfanas. Los que necesitan BD usan la fixture `db` (`tests/conftest.py`): una base de datos propia, `<POSTGRES_DB>_test`, que se crea si no existe y se vacía tras cada test; nunca la de la aplicación. El catálogo de proveedores se sustituye con `monkeypatch`. Al cambiar esa lógica, añadir o ajustar su test.
- **Capas:** `app/tools` no importa de `app/services` (los servicios sí usan las herramientas). Lo que compartan va en `app/tools` (p. ej. `tools/domains.py`).
- Rutas tipadas estrictamente mediante esquemas de entrada y salida de Pydantic.
- Operaciones asíncronas (`async def`) para llamadas a base de datos y endpoints I/O.
- Todo lo lento o que sale a la red (WHOIS/RDAP, resolución DNS, capturas de pantalla, envío de solicitudes de takedown, comprobaciones periódicas de si el activo sigue en línea) se delega siempre a tareas en segundo plano (`backend/app/workers/`), nunca dentro de la petición HTTP.
- Migraciones gestionadas siempre con Alembic; evitar creación directa de esquemas sin control de versiones. Todo modelo nuevo debe importarse en `models/__init__.py` para que `alembic revision --autogenerate` lo detecte.
- Dependencias: añadir en `requirements.in` y regenerar el lock con `uv pip compile requirements.in --python-version 3.12 -o requirements.txt`. Nunca editar `requirements.txt` a mano.

### Frontend (React / TypeScript)
- **Lint:** [Oxlint](https://oxc.rs) (`frontend/.oxlintrc.json`, versión exacta en `package.json`): `docker compose exec frontend npm run lint` debe pasar sin avisos. Se usa Oxlint y no ESLint porque `typescript-eslint` necesita la API de compilador de TypeScript, que TypeScript 7 ya no publica. Reglas clave: `react/rules-of-hooks` y `react/exhaustive-deps` (dependencias que faltan), como errores. Desactivadas a propósito: `exhaustive-effect-dependencies` (los contadores `version`/`refreshKey` se ponen en las dependencias para forzar recargas), `set-state-in-effect` e `incompatible-library` (pensadas para el React Compiler, que no se usa). Para silenciar un caso concreto, `// oxlint-disable-next-line regla` con el motivo encima.
- **Componentes elegidos al renderizar** (p. ej. el icono de una herramienta): con `ToolIcon` (`features/tools/ToolIcon.tsx`) o `createElement`, no con `const Icon = toolIcon(…)` (la regla `static-components` lo marca). Los ficheros `.tsx` solo exportan componentes (Fast Refresh): helpers, constantes y contextos van en un `.ts` aparte (p. ej. `features/tools/vpsStatus.ts`).
- **Contenedores de scroll con `relative`:** la app ocupa la ventana (`h-dvh`) y cada página hace scroll en su propio contenedor (`overflow-y-auto`), que debe llevar `relative`. Si no, los inputs ocultos con `position: absolute` (el `sr-only` de un selector de fichero, los inputs nativos de los checkbox y desplegables de Radix) se colocan respecto a la ventana, estiran el documento y aparece un segundo scroll de página con una franja vacía al final.
- TypeScript en modo estricto (`strict: true`). Sin uso de `any`.
- Los tipos que reflejen contratos de la API deben mantenerse sincronizados con los esquemas Pydantic del backend.
- Para listados grandes (activos, casos, historial de comprobaciones), utilizar virtualización de filas (TanStack Virtual / Table).

---

## Piezas reutilizables

Heredadas de la plantilla:

- `GET /api/v1/health`: estado de PostgreSQL y Redis (`components/common/HealthIndicator.tsx` lo muestra en la UI, solo en la cabecera de Configuración).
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

# Modo producción (lo normal en un servidor: COMPOSE_FILE en .env lo hace por defecto)
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

# Ver logs del backend y workers
docker compose logs -f backend worker

# Tras añadir dependencias npm (el contenedor ejecuta npm install al arrancar)
docker compose restart frontend

# Tras crear migraciones nuevas (se aplican al arrancar el backend)
docker compose restart backend

# Tras cambiar el script o la imagen de captura (capture/runner), la pasarela del VPS
# (capture/gateway), el lanzador o el cortafuegos
docker compose up -d --build capture-runner vps-gateway capture-launcher sandbox-firewall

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