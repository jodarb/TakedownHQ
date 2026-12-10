<div align="center">

<img src="docs/LogoTakedownHQ.png" alt="Logo de TakedownHQ" width="240" />

# TakedownHQ

### Un activo fraudulento dentro. Su retirada, documentada de principio a fin.

**TakedownHQ analiza cada dominio o URL fraudulenta en contenedores aislados, reúne las evidencias, te dice a quién denunciarlo y en qué orden, y sigue cada solicitud hasta que el contenido cae.**
Hecha para equipos de protección de marca, antifraude y CTI que gestionan a diario la retirada de phishing, suplantaciones y webs maliciosas.

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat-square&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Celery](https://img.shields.io/badge/Celery_+_Redis-5-37814A?style=flat-square&logo=celery&logoColor=white)](https://docs.celeryq.dev/)
[![React](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-7-3178C6?style=flat-square&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind-4-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![Vite](https://img.shields.io/badge/Vite-8-646CFF?style=flat-square&logo=vite&logoColor=white)](https://vitejs.dev/)
[![Licencia: MIT o Apache 2.0](https://img.shields.io/badge/Licencia-MIT_o_Apache_2.0-green?style=flat-square)](#-licencia)

</div>

<img src="docs/captura-detalle.png" alt="Ficha de un activo en TakedownHQ: ciclo de vida, historial de estados y detalles del artefacto, del estado y del proveedor" width="100%" />

## Por qué TakedownHQ

Retirar una web de phishing a mano es abrir WHOIS en una pestaña, el DNS en otra, buscar el contacto de abuso del hosting, hacer capturas, copiar el correo de denuncia de la última vez y apuntar en una hoja de cálculo cuándo lo enviaste. Y visitar la web desde tu red le dice al atacante quién le está mirando.

TakedownHQ sustituye esa rutina por **un activo dado de alta**:

- **Todo el análisis, solo.** WHOIS, DNS, hosting, subdominios, capturas, análisis del kit de phishing, certificado TLS, contenido descargable y plataforma, lanzados al registrar el activo, al cambiar de estado o cuando tú quieras.
- **A quién denunciarlo, y en qué orden.** Registrador, hosting, CDN, DNS, plataforma, registro del TLD y listas de bloqueo, ordenados según la naturaleza del activo y con su canal de abuso, cada uno con la herramienta que lo identificó.
- **Cada solicitud, con su rastro.** Un caso por activo, con las solicitudes a cada vía, sus evidencias, las respuestas del proveedor y su cronología. Arrastra el correo ya enviado y la solicitud se rellena sola.
- **Sin dar la cara.** Las visitas a los sitios maliciosos salen de contenedores efímeros y aislados, y pueden salir por tu propio VPS. Nada toca al objetivo desde la IP del servidor sin tu permiso expreso.
- **Tuya.** Autoalojada con Docker Compose, para redes internas o detrás de una VPN. Los activos, las evidencias y los registros se quedan en tu servidor.

## Cómo funciona

```
  ┌──────────────┐    ┌───────────────────────────────┐    ┌──────────────────────────────┐
  │  Activo      │ ─▶ │  Herramientas en paralelo     │ ─▶ │  Vías de takedown            │
  │  dominio     │    │  WHOIS · DNS · hosting · CT   │    │  registrador · hosting · CDN │
  │  URL         │    │  captura y kit de phishing    │    │  DNS · plataforma · TLD      │
  │  (defanged   │    │  TLS · descarga · plataforma  │    │  listas de bloqueo           │
  │   admitido)  │    │  en contenedores aislados     │    │  ordenadas y con su canal    │
  └──────────────┘    └───────────────────────────────┘    └──────────────┬───────────────┘
                                                                          │
  ┌──────────────┐    ┌───────────────────────────────┐    ┌──────────────▼───────────────┐
  │  Retirado    │ ◀─ │  ¿Sigue en línea?             │ ◀─ │  Caso y solicitudes          │
  │  (o vuelve:  │    │  DNS · estado RDAP · HTTP     │    │  evidencias · respuestas     │
  │  Reactivado) │    │  cada N horas                 │    │  cronología                  │
  └──────────────┘    └───────────────────────────────┘    └──────────────────────────────┘
```

Cada activo recorre un **ciclo de vida** que se cambia pulsando el diagrama de su ficha:

```
  Detectado ──▶ Confirmado ──▶ Solicitado ──▶ Retirado
                    │              │             │
                    ▼              ▼             ▼
               Descartado      Rechazado     Reactivado  (vuelve a estar en línea)
```

Las herramientas **proponen y el analista decide**: sugieren «Solicitado» cuando envías la primera solicitud y «Retirado» cuando el sitio cae, proponen IOCs y proveedores para el catálogo, pero no cambian nada por su cuenta. La única excepción es «Reactivado»: un activo retirado que vuelve a estar en línea se marca solo, porque requiere atención inmediata.

<table>
  <tr>
    <td width="50%"><img src="docs/captura-vias.png" alt="Vías de takedown de un activo: registrador, hosting, DNS y listas de bloqueo con sus canales" /></td>
    <td width="50%"><img src="docs/captura-caso.png" alt="Caso de un activo con dos solicitudes enviadas y sus evidencias" /></td>
  </tr>
  <tr>
    <td align="center"><sub>Vías de takedown, ordenadas y con su canal de abuso</sub></td>
    <td align="center"><sub>El caso: solicitudes a cada vía y evidencias</sub></td>
  </tr>
</table>

## ✨ Funcionalidades

<img src="docs/captura-lista.png" alt="Lista de activos con estado, aviso de posible caída o reactivación, plataforma y cliente" width="100%" />

| | |
|---|---|
| 🧪 **Análisis aislado** | Cada visita a un sitio malicioso, en un contenedor efímero con Chromium que solo llega a IPs públicas y se destruye al terminar |
| 🎣 **Kit de phishing al descubierto** | Qué datos pide (contraseña, tarjeta, OTP, DNI, IBAN…), adónde los envía, indicadores de kit (bots de Telegram, webhooks, Firebase…) y dominios hermanos del certificado |
| 🧭 **Vías de takedown** | A quién denunciar y en qué orden según la naturaleza del activo (registro malicioso, sitio comprometido o abuso de plataforma), con sus canales de abuso |
| 📁 **Casos y solicitudes** | Un caso por activo con sus solicitudes, evidencias, respuestas y cronología; el canal conocido ya rellenado y el correo enviado (`.eml`) leído para completar la solicitud |
| 🔁 **Seguimiento periódico** | «¿Sigue en línea?» cada N horas desde que pides la retirada; avisa de la posible caída y marca lo que vuelve |
| 🕵️ **Salida por VPS** | Las herramientas que tocan al objetivo pueden salir por tu VPS con WireGuard; si el túnel cae, fallan en vez de salir por la IP del servidor |
| 🧷 **IOCs** | Las herramientas los proponen y tú los aceptas, con TLP, confianza y etiquetas; exportación a CSV, STIX 2.1 (OpenCTI) y MISP, solo lo compartible |
| 📇 **Catálogo de proveedores** | Canales de denuncia y reglas para reconocer cada proveedor; los descubiertos se añaden con un clic |
| 🗂️ **Acciones en masa** | Cambiar estado, cliente o naturaleza, añadir notas o evidencias, apagar periódicas y eliminar, hasta 2.000 activos a la vez |
| 🔐 **Usuarios y visibilidad** | Roles lector · analista · admin · master, y visibilidad por cliente: lo que un usuario no ve no existe para él |
| 📜 **Auditoría** | Registros de actividad, administración, usuarios y acceso (como el `access.log` de Apache), filtrables y exportables |

## 🔎 Fuentes

Ninguna necesita clave de API.

| Herramienta | De dónde saca los datos |
|---|---|
| **WHOIS (RDAP)** | RDAP del registro de cada TLD (bootstrap de IANA) y ficha del TLD en IANA |
| **Registros DNS** | Resolvers públicos (1.1.1.1 y 8.8.8.8 por defecto), nunca el de tu red |
| **Hosting** | DNS de Team Cymru (ASN) y RDAP del RIR (red y contacto de abuso) |
| **Subdominios** | Certificate Transparency: crt.sh y, si falla, Cert Spotter |
| **Webs y capturas · Descubrimiento de rutas · Contenido descargable · ¿Sigue en línea?** | El propio sitio, visitado desde un contenedor aislado (y por tu VPS, si lo configuras) |
| **Detección de plataforma** | Nada externo: tu catálogo de proveedores y una lista integrada de unas 80 plataformas |

[docs/HERRAMIENTAS.md](docs/HERRAMIENTAS.md) tiene cada herramienta: a qué activos aplica, qué obtiene, sus parámetros y sus valores por defecto.

## 🚀 Puesta en marcha

Solo necesitas Docker y Docker Compose (v2.24+), en Linux para un servidor.

```bash
git clone https://github.com/jodarb/TakedownHQ.git
cd TakedownHQ

cp .env.example .env     # en un servidor: modo producción, contraseña de Postgres y clave de cifrado

docker compose up -d --build
```

1. Abre `http://localhost:5173` (o tu `FRONTEND_PORT`) y entra. En el primer arranque se crea el usuario master **`admin` / `admin`**, y un aviso se queda visible hasta que cambies la contraseña. Hazlo antes de pasar a producción, o pon antes `MASTER_USERNAME` / `MASTER_PASSWORD` en `.env`.
2. En **Configuración**, configura el **VPS de salida** y activa «Salir por el VPS» en las herramientas que visitan los sitios. Revisa los disparadores de cada herramienta.
3. Crea tus **clientes** en la barra lateral y da de alta tu primer dominio o URL con el formulario rápido.

La primera vez tarda varios minutos: construye las imágenes, incluida la de captura (unos 2 GB). Los datos viven en los volúmenes `pgdata`, `evidence` y `captures`.

**Instalarla en un servidor** (modo producción, proxy inverso con HTTPS, configuración inicial completa, copias de seguridad y restauración): [docs/INSTALACION.md](docs/INSTALACION.md).

**Actualizar a una versión nueva**

```bash
git fetch --tags
git checkout v1.1.0          # la versión nueva
docker compose up -d --build
```

La base de datos se actualiza sola al arrancar. Antes, haz una copia de seguridad y lee en [CHANGELOG.md](CHANGELOG.md) las notas «Al actualizar» de las versiones que saltas. **Nunca uses `docker compose down -v`**: `-v` borra la base de datos, las evidencias y las capturas.

## 🔑 Secretos

TakedownHQ no necesita claves de API. El único secreto propio es la **configuración de WireGuard del VPS de salida**, que incluye su clave privada: se pega en **Configuración → VPS de salida**, nunca vuelve a salir por la API y se guarda **cifrada** en la base de datos con `SECRETS_ENCRYPTION_KEY` de `.env`.

Esa clave nunca va a la base de datos. **Guárdala junto a las copias de seguridad**: sin ella no se puede leer lo cifrado y habría que volver a pegar la configuración del VPS. Admite varias claves separadas por comas para rotarla. Cómo generarla: [docs/INSTALACION.md](docs/INSTALACION.md#2-configuración-env).

Las contraseñas de los usuarios se guardan con argon2id, y la sesión es una cookie `HttpOnly`, `Secure` y `SameSite=Strict`.

## 🕵️ Qué sale de tu red

- **Consultas a servicios públicos** (RDAP, DNS, Team Cymru, crt.sh, Cert Spotter): salen siempre directas, porque no tocan al objetivo. El servicio ve qué dominio o IP consultas.
- **Visitas al objetivo** (capturas, rutas, descargas, «¿Sigue en línea?»): salen de un contenedor efímero en una red aislada que no ve la base de datos, Redis ni tu red local. Un cortafuegos en el host bloquea cualquier destino que no sea una IP pública. Con un VPS configurado, salen por él; si el túnel cae, la ejecución falla.
- **Sin permiso, nada toca al objetivo desde la IP del servidor**: las acciones manuales piden confirmación cada vez y las automáticas necesitan un permiso expreso en la configuración de cada herramienta.
- **Nada se envía al sitio**: ni datos de prueba en los formularios, ni denuncias. Las solicitudes de retirada las envías tú.

Detalles: [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md).

## 🧱 Por dentro

| Capa | Stack |
|---|---|
| Backend | Python 3.12+ · FastAPI · Pydantic v2 · SQLAlchemy 2 (async) · Alembic · PostgreSQL 16 |
| Herramientas | Celery + Redis: worker para las ejecuciones y beat para las periódicas; ninguna sale a la red dentro de una petición HTTP |
| Aislamiento | Lanzador con el único acceso a Docker, contenedores de captura efímeros (Chromium + Playwright), cortafuegos `iptables` del sandbox y túnel WireGuard (gluetun) |
| Frontend | React 19 · TypeScript · Vite · Tailwind CSS v4 · shadcn/ui |
| Entrega | Docker Compose: en producción nginx sirve la UI compilada y hace de proxy de `/api`; solo se publica la web |

## 📚 Documentación

| Documento | Contenido |
|---|---|
| [docs/INSTALACION.md](docs/INSTALACION.md) | Requisitos, instalación en un servidor, configuración inicial, salida por un VPS, copias de seguridad, restauración, actualización y solución de problemas |
| [docs/HERRAMIENTAS.md](docs/HERRAMIENTAS.md) | Cada herramienta: a qué activos aplica, qué obtiene, sus parámetros y sus valores por defecto |
| [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) | Servicios, redes y aislamiento: cómo se protege el servidor al analizar sitios maliciosos |
| [docs/API.md](docs/API.md) | Índice de la API REST y permisos de cada endpoint |
| [docs/MODELO-DATOS.md](docs/MODELO-DATOS.md) | Tablas, relaciones y enums |
| [CHANGELOG.md](CHANGELOG.md) | Cambios de cada versión y qué hacer al actualizar |
| [SECURITY.md](SECURITY.md) | Cómo informar de una vulnerabilidad (reporte privado de GitHub, nunca un issue público) |

## 📄 Licencia

A tu elección, [MIT](LICENSE-MIT) o [Apache 2.0](LICENSE-APACHE). Salvo que indiques lo contrario, cualquier contribución que envíes se licencia igualmente bajo ambas.

---

<div align="center">
<sub>Para equipos de takedown, antifraude y CTI · Autoalojada · Roles lector / analista / admin / master</sub>
</div>
