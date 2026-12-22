# Instalación y operación

Guía para instalar TakedownHQ en un servidor y mantenerlo: requisitos, configuración, primer arranque, salida por un VPS, copias de seguridad, actualizaciones y solución de problemas. Para probarla en tu equipo basta con la [puesta en marcha del README](../README.md#-puesta-en-marcha).

## Antes de instalar

> **Usuarios locales con roles** (lector, analista, admin y master). En el primer arranque se crea el usuario master **`admin` / `admin`** (o pon `MASTER_USERNAME` y `MASTER_PASSWORD` en `.env`); mientras siga con esa contraseña, la web muestra un aviso: cámbiala antes de pasar a producción. Aun así, **no la publiques directamente en Internet**: sírvela por HTTPS detrás de una VPN o un proxy inverso (ver [Acceso a la web](#4-acceso-a-la-web)), y no expongas Postgres ni Redis.

Hay dos modos: **desarrollo** (`docker-compose.yml` solo: servidor de Vite y recarga en caliente) y **producción** (`docker-compose.yml` + `docker-compose.prod.yml`: la UI compilada servida por nginx, sin recarga, con reinicio automático y solo la web publicada). En un servidor, usa siempre el de producción.

## Requisitos

| Requisito | Detalle |
|---|---|
| Sistema | **Linux** (x86_64 o arm64) con Docker Engine 24+ y Docker Compose v2.24+. Docker Desktop (macOS o Windows) sirve para probarla en un equipo, no para un servidor |
| Cortafuegos | `iptables` operativo en el host (el mismo que usa Docker). El servicio `sandbox-firewall` usa la red del host y la capacidad `NET_ADMIN` |
| VPS de salida (opcional, recomendado) | Un VPS con WireGuard (y `/dev/net/tun` en el servidor) o con acceso SSH, o un proxy SOCKS5 (ver [Salida por un VPS](#salida-por-un-vps)) |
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
| `SECRETS_ENCRYPTION_KEY` | Clave para cifrar la configuración del VPS y las claves de API guardadas desde la web. Genérala con el comando de abajo. **Guárdala junto a las copias de seguridad:** sin ella no se puede leer lo cifrado |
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
2. **Configuración → VPS de salida** (recomendado; ver [Salida por un VPS](#salida-por-un-vps)): elige el método (WireGuard, SSH o SOCKS5), rellena sus datos, pulsa «Guardar» y luego «Probar conexión». Debe mostrar la IP pública del VPS o del proxy, **no la del servidor**.
3. **Configuración → Herramientas.** Revisa cada herramienta y pulsa «Guardar cambios» en cada una:
   - En las que visitan el sitio (**Webs y capturas**, **¿Sigue en línea?**, **Descubrimiento de rutas** y **Contenido descargable**), activa **«Salir por el VPS»**.
   - Deja **desactivado** «Permitir ejecuciones automáticas por la IP del servidor», salvo que aceptes de forma expresa que el servidor contacte con los sitios maliciosos.
   - Revisa los **disparadores**: qué se lanza al registrar un activo y al cambiar de estado, una vez o de forma periódica. Por defecto, al registrar se lanzan WHOIS, DNS, Hosting, Subdominios, «¿Sigue en línea?» y «Contenido descargable», y «¿Sigue en línea?» se repite cada 6 h desde que el activo pasa a «Solicitado». «Webs y capturas» y «Descubrimiento de rutas» son manuales.
   - Para vigilar los activos ya retirados, añade a «¿Sigue en línea?» el disparador «al pasar a Retirado» en modo periódico. Si quieres que marque «Retirado» sin preguntar, pon «Cambiar el estado automáticamente» a 1 (por defecto solo lo sugiere).
   - En **Descubrimiento de rutas**, sube tu diccionario con «Subir diccionario (.txt)» si el básico que trae no te basta.
4. **Configuración → Dominios legítimos:** revisa la lista precargada (Google, Microsoft, GitHub…) y añade las plataformas y los dominios propios de tus clientes. Las herramientas no los tratan como sospechosos.
5. **Configuración → General:** días sin cambio de estado tras los que se apagan las comprobaciones periódicas (30), antigüedad para el aviso de «registro reciente» (90 días), tamaño máximo de evidencia (50 MB), TLP por defecto de los IOCs (AMBER) y días que se guarda el registro de acceso (30).
6. **Proveedores:** una instalación nueva trae unos 30 proveedores conocidos con sus canales de denuncia. Revísalos y añade los habituales de tu operación. También se añaden con un clic desde las vías de takedown de cada activo.
7. **Clientes:** créalos en la barra lateral («Nuevo cliente»).
8. **Prueba:** da de alta un dominio con el formulario rápido de la barra lateral. En su detalle, comprueba que las herramientas se ejecutan y que las que salen por el VPS lo indican («VPS» en verde).

### Logo de la empresa

Para mostrar el logo de tu empresa en la cabecera, a la derecha de la marca de TakedownHQ, guárdalo en la raíz del repositorio en el servidor, un fichero por tema, y reconstruye con `docker compose up -d --build frontend`:

| Fichero | Se usa en |
|---|---|
| `logo-light.png` | Tema claro: un logo con letras oscuras |
| `logo-dark.png` | Tema oscuro: un logo con letras blancas o claras |

Si solo hay uno de los dos, se usa en ambos temas; si no hay ninguno, no se muestra nada. Para cambiar o quitar un logo, sustituye o borra su fichero y reconstruye. Lo ideal es un PNG con fondo transparente y poco margen vacío. Están en `.gitignore`: `git pull` y las actualizaciones no los tocan.

## Salida por un VPS

Sin VPS, las herramientas que visitan los sitios maliciosos lo hacen desde la IP de tu servidor y se la revelan a quien los opera. Hay tres métodos para evitarlo; la página de configuración explica los pros y contras de cada uno.

| Método | Qué necesitas | A tener en cuenta |
|---|---|---|
| **WireGuard** | Un VPS con un servidor WireGuard con reenvío y NAT hacia Internet, y `/dev/net/tun` en tu servidor | Cifrado y el más rápido. Hay que instalar y configurar WireGuard |
| **SSH** | Un VPS al que se entre por SSH con clave (sin instalar nada más) | Cifrado. Más lento con mucho tráfico (una sola conexión). El VPS debe permitir el reenvío de puertos (`AllowTcpForwarding`, activo por defecto) |
| **SOCKS5** | Un proxy SOCKS5: tuyo o de un proveedor (también residenciales) | **No cifra** entre tu servidor y el proxy: el usuario, la contraseña y los dominios visitados viajan en claro. El proveedor del proxy ve el tráfico |

Con los tres, los nombres de dominio se resuelven en el otro extremo y, si la salida cae, las ejecuciones fallan en lugar de salir por la IP del servidor. El VPS o el proxy debe tener una IP pública; si está en una red privada, añade su rango a `SANDBOX_FIREWALL_ALLOW`.

1. **En `.env`**, define `SECRETS_ENCRYPTION_KEY` (ver [Configuración](#2-configuración-env)). La configuración incluye claves privadas o contraseñas y se guarda cifrada.
2. **Prepara el VPS o el proxy** según el método:
   - **WireGuard:** instala el servidor y genera el fichero de cliente (formato wg-quick: una sección `[Interface]` y un `[Peer]`).
   - **SSH:** crea un usuario dedicado (p. ej. `tunnel`). En tu equipo, genera una clave sin frase de paso solo para esto: `ssh-keygen -t ed25519 -N "" -f takedownhq`. Añade `takedownhq.pub` al `~/.ssh/authorized_keys` de ese usuario con `restrict,port-forwarding` delante de la línea, para que la clave solo sirva para reenviar tráfico (sin terminal ni comandos). Copia también la clave pública del servidor: `cat /etc/ssh/ssh_host_ed25519_key.pub` en el VPS. La app solo se conecta si el servidor presenta esa clave.
   - **SOCKS5:** host, puerto y, si los pide, usuario y contraseña (sin espacios ni `@ : # \`).
3. **En Configuración → VPS de salida**, elige el método, rellena sus datos y pulsa «Probar conexión». En SSH, el resumen muestra la clave pública del cliente y las huellas de las del servidor, para comprobarlas.
4. **En Configuración → Herramientas**, activa «Salir por el VPS» en las herramientas que visitan los sitios.

Recomendado en un VPS propio (WireGuard o SSH): un cortafuegos que impida reenviar su tráfico a redes privadas y a `169.254.0.0/16` (metadatos del proveedor).

La salida se levanta sola cuando hace falta. En el detalle de cada activo, las herramientas indican por dónde salen y si el VPS está disponible. Si el VPS cae, un aviso en la cabecera lo indica y permite desactivar las herramientas afectadas.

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
| `.env` | Carpeta del proyecto | Sin `SECRETS_ENCRYPTION_KEY` no se puede leer la configuración del VPS ni las claves de API guardadas desde la web (hay que volver a pegarlas) |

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

Cada versión tiene su etiqueta (`v1.0.0`, `v1.1.0`…) y sus cambios en [CHANGELOG.md](../CHANGELOG.md). Antes de actualizar, lee las notas de las versiones que vas a saltar: si hay que hacer algo a mano, lo indican en «Al actualizar».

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
| Tras actualizar, Docker da un error de puertos con `127.0.0.1:127.0.0.1:…` | Los puertos de `.env` llevan solo el número. Quita el prefijo `127.0.0.1:` de `FRONTEND_PORT`, `POSTGRES_EXPOSE_PORT` y `REDIS_EXPOSE_PORT` |
| Guardar el VPS da un error de cifrado | Falta `SECRETS_ENCRYPTION_KEY` en `.env`, o ha cambiado. Ponla y ejecuta `docker compose up -d` |
| Las herramientas con VPS fallan con «túnel no disponible» | Pulsa «Probar conexión»: el mensaje dice la causa (no se llega al host o al puerto, usuario o contraseña del SOCKS5, clave del servidor SSH distinta, clave del cliente rechazada…). Con WireGuard, comprueba también que el servidor tenga `/dev/net/tun`. Mientras tanto, esas herramientas no salen por la IP del servidor |
| He perdido la contraseña del master | `docker compose exec backend python -m app.cli reset-password admin` (o tu usuario master) muestra una temporal nueva (y lo desbloquea) |
| El login no se queda (vuelve a pedir usuario) | Entras por HTTP a una dirección que no es `localhost`: la cookie de sesión es `Secure`. Usa HTTPS o pon `SESSION_COOKIE_SECURE=false` en `.env` |
| Docker avisa de que la red `takedownhq-sandbox` no coincide | Recréala: `docker compose down && docker compose up -d --build`. Sin `-v` no se borran datos |
