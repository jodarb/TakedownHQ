<div align="center">

<img src="docs/LogoTakedownHQ.png" alt="TakedownHQ" width="260" />

# TakedownHQ

**Plataforma centralizada de gestión de takedowns**

Detecta, documenta y derriba dominios y URLs fraudulentas,<br />
con las vías de retirada adecuadas para cada activo.

![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![React 19](https://img.shields.io/badge/React_19-20232A?style=flat-square&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white)
![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL_16-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Celery + Redis](https://img.shields.io/badge/Celery_+_Redis-37814A?style=flat-square&logo=celery&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker_Compose-2496ED?style=flat-square&logo=docker&logoColor=white)

</div>

---

TakedownHQ es una aplicación web para equipos que gestionan la retirada de contenido fraudulento en Internet: phishing, suplantaciones de marca, webs maliciosas y ficheros dañinos. Registra cada activo, lo analiza de forma automática y aislada, reúne las evidencias, propone a quién denunciarlo y sigue su estado hasta que se retira.

## Funcionalidades

**Activos y ciclo de vida**
- Dominios y URLs, con alta rápida y normalización (admite valores *defanged* como `hxxps://ejemplo[.]com`).
- Clientes, naturaleza del activo (registro malicioso, sitio comprometido o abuso de una plataforma) y ciclo de vida: detectado → confirmado → solicitado → retirado, con las ramas rechazado, reactivado y descartado.
- Historial de cada cambio de estado, cliente y naturaleza, con su hora en UTC. Cada activo tiene un identificador visible e inmutable (`#12`).
- Lista con filtros, ordenación por cualquier columna y acciones en masa: cambiar el estado, asignar cliente, añadir notas o evidencias, apagar o reanudar las comprobaciones periódicas y eliminar.

**Análisis automático**

Cada herramienta se lanza al registrar el activo, al cambiar de estado (una vez o de forma periódica) o a mano.

| Herramienta | Qué obtiene |
|---|---|
| WHOIS (RDAP) | Registrador y su contacto de abuso, fecha de creación del dominio y operador del TLD |
| Registros DNS | A, AAAA, CNAME, MX, NS, TXT, SOA y CAA |
| Hosting | IPs, ASN, red, país, CDN y contacto de abuso |
| Subdominios | Subdominios conocidos por Certificate Transparency |
| Webs y capturas | Captura de pantalla, redirecciones, cambios entre visitas, análisis del phishing (qué datos pide, adónde los envía, indicadores de kit) y certificado TLS |
| ¿Sigue en línea? | Si el activo sigue activo (DNS, suspensión en el registro y respuesta web). Sugiere «Retirado» y marca como «Reactivado» lo que vuelve |
| Descubrimiento de rutas | Rutas de una web a partir de un diccionario editable (paneles, kits, ficheros expuestos) |
| Contenido descargable | Si una URL sirve un fichero (APK, ejecutable, documento con macros…): su tipo real y sus hashes, y lo guarda como evidencia sin abrirlo |

Más detalle en [docs/HERRAMIENTAS.md](docs/HERRAMIENTAS.md).

**Seguridad operativa**
- Las herramientas que visitan los sitios maliciosos lo hacen en **contenedores efímeros y aislados**, que solo llegan a IPs públicas y se destruyen tras cada visita.
- Pueden **salir por un VPS propio con WireGuard** para no revelar la IP del servidor. Si el túnel cae, la ejecución falla: nunca sale por la IP del servidor.
- **Nada contacta con un objetivo desde la IP del servidor sin permiso expreso:** las acciones manuales piden confirmación y las automáticas necesitan un permiso explícito en la configuración.
- Las evidencias se descargan siempre como fichero adjunto y nunca se abren en el navegador. Los dominios y URLs maliciosos se muestran *defanged*.

**Takedown e inteligencia**
- **Vías de takedown:** a partir de lo que encuentran las herramientas, propone a quién denunciar y en qué orden (registrador, hosting, CDN, DNS, registro del TLD y listas de bloqueo), con sus canales de abuso.
- **Catálogo de proveedores** con sus canales de denuncia y las reglas para reconocerlos. Los proveedores descubiertos se añaden con un clic.
- **IOCs:** las herramientas proponen indicadores (IPs, URLs, dominios hermanos del certificado, destinos del phishing, hashes) y el analista los acepta. Cada uno lleva TLP, confianza y etiquetas, y se exportan a **CSV, STIX 2.1 (OpenCTI) y MISP**, solo los compartibles y con TLP que lo permita.
- **Evidencias** por activo, con título, nota y SHA-256, subidas a mano o guardadas por las herramientas.

## Antes de instalar

> **Usuarios locales con roles** (lector, analista, admin y master), sin MFA de momento. En el primer arranque se crea el usuario master **`admin` / `admin`** (o pon `MASTER_USERNAME` y `MASTER_PASSWORD` en `.env`); mientras siga con esa contraseña, la web muestra un aviso: cámbiala antes de pasar a producción. Aun así, **no la publiques directamente en Internet**: sírvela por HTTPS detrás de una VPN o un proxy inverso (ver [Acceso a la web](#4-acceso-a-la-web)), y no expongas Postgres ni Redis.

Hay dos modos: **desarrollo** (`docker-compose.yml` solo: servidor de Vite y recarga en caliente) y **producción** (`docker-compose.yml` + `docker-compose.prod.yml`: la UI compilada servida por nginx, sin recarga, con reinicio automático y solo la web publicada). En un servidor, usa siempre el de producción.

## Requisitos

| Requisito | Detalle |
|---|---|
| Sistema | **Linux** (x86_64 o arm64) con Docker Engine 24+ y Docker Compose v2.24+. Docker Desktop (macOS o Windows) sirve para probarla en un equipo, no para un servidor |
| Cortafuegos | `iptables` operativo en el host (el mismo que usa Docker). El servicio `sandbox-firewall` usa la red del host y la capacidad `NET_ADMIN` |
| VPS de salida (opcional, recomendado) | `/dev/net/tun` disponible en el servidor, y un VPS con WireGuard (ver [Salida por un VPS](#salida-por-un-vps)) |
| Memoria | 4 GB mínimo; 8 GB recomendado. Cada contenedor de captura puede usar hasta 1 GB y se lanzan dos a la vez |
| Disco | Unos 5 GB para las imágenes (la de captura, con Chromium, ronda los 2 GB), más el crecimiento de la base de datos, las capturas y las evidencias |
| Red | Salida a Internet (RDAP, DNS públicos, crt.sh y los sitios que se analizan). No hace falta abrir puertos de entrada, salvo el de tu proxy o tu VPN |

## Prueba rápida en local

Para verla funcionar en tu equipo:

```bash
git clone https://github.com/jodarb/TakedownHQ.git
cd TakedownHQ
cp .env.example .env
docker compose up -d --build
```

Abre `http://localhost:5173` y entra con el usuario `admin` y la contraseña `admin` (la web te avisará hasta que la cambies). La primera vez tarda varios minutos (construye las imágenes y descarga la de captura). Para instalarla en un servidor, sigue la sección siguiente.

## Instalación en un servidor

### 1. Descarga

```bash
git clone https://github.com/jodarb/TakedownHQ.git
cd TakedownHQ
git checkout $(git describe --tags --abbrev=0)   # la última versión publicada
cp .env.example .env
```

### 2. Configuración (`.env`)

| Variable | Qué poner |
|---|---|
| `COMPOSE_FILE` | `docker-compose.yml:docker-compose.prod.yml` (descomenta la línea): modo producción |
| `POSTGRES_PASSWORD` | Una contraseña larga y aleatoria (`openssl rand -hex 32`; no dejes `app`). En producción es obligatoria |
| `SECRETS_ENCRYPTION_KEY` | Clave para cifrar la configuración del VPS. Genérala con el comando de abajo. **Guárdala junto a las copias de seguridad:** sin ella no se puede leer lo cifrado |
| `FRONTEND_PORT` | Puerto de la web en el servidor (`5173` por defecto). Solo el número |
| `SANDBOX_FIREWALL_ALLOW` | Vacío. Solo si tu VPS de salida está en una red privada, su rango CIDR |

```bash
# Genera SECRETS_ENCRYPTION_KEY
docker run --rm python:3.12-slim sh -c "pip -q install cryptography && python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'"
```

En producción solo se publica la web, y solo en `127.0.0.1` (`FRONTEND_BIND`): se llega a ella a través del proxy inverso o la VPN. Postgres, Redis y la API no se publican en el host. En desarrollo, Postgres y Redis se publican solo en `127.0.0.1`.

### 3. Arranque y comprobación

```bash
docker compose up -d --build
docker compose ps
```

Todos los servicios deben estar `Up`, salvo `capture-runner`, que solo construye la imagen de captura y termina al momento (`Exited (0)`). `sandbox-firewall` debe estar `healthy`: sin él no arranca `capture-launcher` ni se hace ninguna captura. Es una protección a propósito.

```bash
curl -s http://127.0.0.1:5173/api/v1/health   # {"status":"ok","database":"ok","redis":"ok"}
```

La base de datos se prepara sola al arrancar. El primer arranque tarda varios minutos: construye las imágenes, incluida la de captura (unos 2 GB).

### 4. Acceso a la web

Publica `http://127.0.0.1:5173` a través de un proxy inverso **con autenticación**, o deja el acceso solo por VPN. Ejemplo con nginx, HTTPS y usuario y contraseña:

```nginx
server {
    listen 443 ssl;
    server_name takedownhq.example.com;
    ssl_certificate     /etc/letsencrypt/live/takedownhq.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/takedownhq.example.com/privkey.pem;

    auth_basic           "TakedownHQ";
    auth_basic_user_file /etc/nginx/takedownhq.htpasswd;   # htpasswd -c /etc/nginx/takedownhq.htpasswd <usuario>
    client_max_body_size 60m;                               # evidencias (50 MB por defecto)

    location / {
        proxy_pass http://127.0.0.1:5173;
        proxy_set_header Host $host;
        # IP del cliente para el registro de auditoría. Se sustituye (no se añade) para que el
        # cliente no pueda falsearla.
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }
}
```

La API va por la misma URL (`/api`), así que no hace falta publicar el backend. Si subes el tamaño máximo de las evidencias en la configuración, sube también `client_max_body_size`.

### 5. Configuración inicial en la consola web

Antes de dar de alta activos, sigue este orden:

1. **Estado:** en **Configuración**, el indicador junto al título debe mostrar la API, PostgreSQL y Redis en verde.
2. **Configuración → VPS de salida** (recomendado; ver [Salida por un VPS](#salida-por-un-vps)): pega el fichero de cliente de WireGuard, pulsa «Guardar» y luego «Probar conexión». Debe mostrar la IP pública del VPS, **no la del servidor**.
3. **Configuración → Herramientas.** Revisa cada herramienta y pulsa «Guardar cambios» en cada una:
   - En las que visitan el sitio (**Webs y capturas**, **¿Sigue en línea?**, **Descubrimiento de rutas** y **Contenido descargable**), activa **«Salir por el VPS»**.
   - Deja **desactivado** «Permitir ejecuciones automáticas por la IP del servidor», salvo que aceptes de forma expresa que el servidor contacte con los sitios maliciosos.
   - Revisa los **disparadores**: qué se lanza al registrar un activo y al cambiar de estado, una vez o de forma periódica. Por defecto, al registrar se lanzan WHOIS, DNS, Hosting, Subdominios, «¿Sigue en línea?» y «Contenido descargable», y «¿Sigue en línea?» se repite cada 6 h desde que el activo pasa a «Solicitado». «Webs y capturas» y «Descubrimiento de rutas» son manuales.
   - Para vigilar los activos ya retirados, añade a «¿Sigue en línea?» el disparador «al pasar a Retirado» en modo periódico. Si quieres que marque «Retirado» sin preguntar, pon «Cambiar el estado automáticamente» a 1 (por defecto solo lo sugiere).
   - En **Descubrimiento de rutas**, sube tu diccionario con «Subir diccionario (.txt)» si el básico que trae no te basta.
4. **Configuración → Dominios legítimos:** revisa la lista precargada (Google, Microsoft, GitHub…) y añade las plataformas y los dominios propios de tus clientes. Las herramientas no los tratan como sospechosos.
5. **Configuración → General:** días sin cambio de estado tras los que se apagan las comprobaciones periódicas (30), antigüedad para el aviso de «registro reciente» (90 días), tamaño máximo de evidencia (50 MB) y TLP por defecto de los IOCs (AMBER).
6. **Proveedores:** una instalación nueva trae unos 30 proveedores conocidos con sus canales de denuncia. Revísalos y añade los habituales de tu operación. También se añaden con un clic desde las vías de takedown de cada activo.
7. **Clientes:** créalos en la barra lateral («Nuevo cliente»).
8. **Prueba:** da de alta un dominio con el formulario rápido de la barra lateral. En su detalle, comprueba que las herramientas se ejecutan y que las que salen por el VPS lo indican («VPS» en verde).

## Salida por un VPS

Sin VPS, las herramientas que visitan los sitios maliciosos lo hacen desde la IP de tu servidor y se la revelan a quien los opera. Para evitarlo:

1. **En el VPS**, instala un servidor WireGuard con reenvío y NAT hacia Internet. Recomendado: un cortafuegos que impida reenviar el tráfico del túnel a redes privadas y a `169.254.0.0/16` (metadatos del proveedor).
2. **En `.env`**, define `SECRETS_ENCRYPTION_KEY` (ver [Configuración](#2-configuración-env)). La configuración de WireGuard incluye su clave privada y se guarda cifrada.
3. **En Configuración → VPS de salida**, pega el fichero de cliente (formato wg-quick: una sección `[Interface]` y un `[Peer]`) y pulsa «Probar conexión».
4. **En Configuración → Herramientas**, activa «Salir por el VPS» en las herramientas que visitan los sitios.

El túnel se levanta solo cuando hace falta. En el detalle de cada activo, las herramientas indican por dónde salen y si el VPS está disponible. Si el VPS cae, un aviso en la cabecera lo indica y permite desactivar las herramientas afectadas.

## Operación

### Comandos útiles

```bash
docker compose ps                          # estado de los servicios
docker compose logs -f backend worker      # registros de la API y de las herramientas
docker compose restart worker beat         # reinicia las herramientas y el planificador
docker compose down                        # para (los datos se conservan)
docker compose up -d                       # arranca
```

### Copias de seguridad

Hay que guardar tres cosas. Las dos primeras se pueden copiar en caliente, con la aplicación en marcha:

| Qué | Dónde está | Sin ella |
|---|---|---|
| Base de datos | Volumen `pgdata` | Se pierde todo: activos, historial, IOCs, usuarios, configuración |
| Evidencias y capturas | Volúmenes `evidence` y `captures` | Se pierden los ficheros (la BD sigue apuntando a ellos) |
| `.env` | Carpeta del proyecto | Sin `SECRETS_ENCRYPTION_KEY` no se puede leer la configuración del VPS (hay que volver a pegarla) |

```bash
cd /ruta/a/TakedownHQ
FECHA=$(date +%F)

# 1. Base de datos (formato propio de pg_dump, comprimido)
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' \
  > takedownhq-db-$FECHA.dump

# 2. Evidencias y capturas (a través del worker, que monta los dos volúmenes)
docker compose run --rm --no-deps -u root -v "$PWD":/backup worker \
  tar czf /backup/takedownhq-ficheros-$FECHA.tgz -C /data evidence captures

# 3. .env, con la clave de cifrado
cp .env takedownhq-env-$FECHA
```

- Guarda las copias **fuera del servidor**. Contienen datos sensibles (evidencias, cuentas de usuario) y, la de `.env`, la clave de cifrado: cífralas o guárdalas en un sitio con acceso restringido.
- Para automatizarlo, pon esos comandos en un script y prográmalo con cron (p. ej. cada noche), borrando las copias de más de N días.
- Comprueba de vez en cuando que una copia se puede restaurar (ver abajo), mejor en otra máquina.

### Restauración

Sirve para recuperar el servidor o para llevar la instalación a otro. Restaura siempre con la **misma versión** de TakedownHQ que hizo la copia, o una posterior: al arrancar, el backend actualiza la base de datos, pero nunca la baja de versión.

```bash
git clone https://github.com/jodarb/TakedownHQ.git && cd TakedownHQ
git checkout v1.0.0                       # la versión de la copia (o una posterior)
cp /ruta/a/takedownhq-env-AAAA-MM-DD .env

# 1. Solo la base de datos, vacía
docker compose up -d --build db
docker compose exec -T db sh -c 'dropdb -U "$POSTGRES_USER" --if-exists "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner' \
  < /ruta/a/takedownhq-db-AAAA-MM-DD.dump

# 2. Evidencias y capturas
docker compose run --rm --no-deps -u root -v /ruta/a:/backup worker \
  tar xzf /backup/takedownhq-ficheros-AAAA-MM-DD.tgz -C /data

# 3. El resto
docker compose up -d --build
```

Para restaurar encima de una instalación que ya funciona, para antes la aplicación (`docker compose stop backend worker beat frontend`) para que nadie esté conectado a la base de datos al borrarla. Los ficheros de la copia se añaden a los que haya y sustituyen a los que tengan el mismo nombre.

### Actualización

Cada versión tiene su etiqueta (`v1.0.0`, `v1.1.0`…) y sus cambios en [CHANGELOG.md](CHANGELOG.md). Antes de actualizar, lee las notas de las versiones que vas a saltar: si hay que hacer algo a mano, lo indican en «Al actualizar».

```bash
cd /ruta/a/TakedownHQ
# 1. Copia de seguridad (ver arriba), al menos de la base de datos
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' \
  > takedownhq-db-antes-de-actualizar.dump

# 2. Nueva versión
git fetch --tags
git checkout v1.1.0

# 3. Reconstruye y arranca
docker compose up -d --build
docker compose ps
docker compose logs backend | tail -20    # las migraciones de la base de datos, si las hay
```

- La base de datos se actualiza sola al arrancar el backend (`alembic upgrade head`). La aplicación no está disponible durante unos minutos.
- Si has tocado algún fichero del repositorio, `git checkout` se negará a cambiar de versión. Pon tus ajustes de Docker en un `docker-compose.override.yml` propio (Git lo ignora) y añádelo al final de `COMPOSE_FILE` (`…:docker-compose.prod.yml:docker-compose.override.yml`) en vez de editar los del repositorio.
- **No uses nunca `docker compose down -v`:** `-v` borra la base de datos, las evidencias y las capturas.

### Volver a la versión anterior

Las migraciones solo van hacia delante: si la nueva versión cambió la base de datos, para volver hay que restaurar la copia hecha antes de actualizar.

```bash
docker compose stop backend worker beat frontend
git checkout v1.0.0                       # la versión anterior
docker compose up -d --build db
docker compose exec -T db sh -c 'dropdb -U "$POSTGRES_USER" "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner' \
  < takedownhq-db-antes-de-actualizar.dump
docker compose up -d --build
```

Lo que se haya hecho en la aplicación después de la copia se pierde. Las evidencias y capturas no hace falta restaurarlas: las que se crearon después quedan en disco sin uso.

### Solución de problemas

| Síntoma | Causa y solución |
|---|---|
| `capture-launcher` no arranca | `sandbox-firewall` no está `healthy`. Revisa `docker compose logs sandbox-firewall`: el host necesita `iptables` y permitir `NET_ADMIN` |
| La web responde «Blocked request. This host is not allowed» | Estás usando el modo de desarrollo (servidor de Vite) detrás del proxy. En un servidor usa el de producción: `COMPOSE_FILE` en `.env` (ver [Configuración](#2-configuración-env)) |
| `docker compose` dice «Define POSTGRES_PASSWORD en .env» | En producción la contraseña de Postgres es obligatoria. Ponla en `.env` |
| Tras actualizar, Docker da un error de puertos con `127.0.0.1:127.0.0.1:…` | Desde la 1.0, los puertos de `.env` llevan solo el número. Quita el prefijo `127.0.0.1:` de `FRONTEND_PORT`, `POSTGRES_EXPOSE_PORT` y `REDIS_EXPOSE_PORT` |
| Guardar el VPS da un error de cifrado | Falta `SECRETS_ENCRYPTION_KEY` en `.env`, o ha cambiado. Ponla y ejecuta `docker compose up -d` |
| Las herramientas con VPS fallan con «túnel no disponible» | Revisa el VPS con «Probar conexión» y que el servidor tenga `/dev/net/tun`. Mientras tanto, esas herramientas no salen por la IP del servidor |
| He perdido la contraseña del master | `docker compose exec backend python -m app.cli reset-password admin` (o tu usuario master) muestra una temporal nueva (y lo desbloquea) |
| El login no se queda (vuelve a pedir usuario) | Entras por HTTP a una dirección que no es `localhost`: la cookie de sesión es `Secure`. Usa HTTPS o pon `SESSION_COOKIE_SECURE=false` en `.env` |
| Docker avisa de que la red `takedownhq-sandbox` no coincide | Recréala: `docker compose down && docker compose up -d --build`. Sin `-v` no se borran datos |

## Documentación

| Documento | Contenido |
|---|---|
| [docs/HERRAMIENTAS.md](docs/HERRAMIENTAS.md) | Cada herramienta: a qué activos aplica, qué obtiene, sus parámetros y sus valores por defecto |
| [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) | Servicios, redes y aislamiento: cómo se protege el servidor al analizar sitios maliciosos |
| [docs/API.md](docs/API.md) | Índice de la API REST. En desarrollo, la documentación interactiva está en `http://127.0.0.1:8000/docs` |
| [CHANGELOG.md](CHANGELOG.md) | Cambios de cada versión y qué hacer al actualizar |

## Seguridad

Para informar de una vulnerabilidad, usa el reporte privado de GitHub (pestaña **Security** → **Report a vulnerability**), nunca un issue público. Detalles en [SECURITY.md](SECURITY.md).

## Licencia

Disponible bajo cualquiera de estas dos licencias, a tu elección:

- [MIT](LICENSE-MIT)
- [Apache 2.0](LICENSE-APACHE)

Salvo que indiques lo contrario, cualquier contribución que envíes para incluirla en el proyecto se licencia igualmente bajo ambas, sin condiciones adicionales.
