# TODO

Pendientes que quedan fuera del plan de trabajo en curso (casos de takedown, herramientas para URLs y el resto de [docs/PLAN.md](docs/PLAN.md)). El detalle de cada punto está en CLAUDE.md → «Pendiente», salvo que se indique otra cosa.

## Antes de producción

- [ ] Cambiar la contraseña del usuario inicial `admin` / `admin`.
- [ ] Publicar la 1.0.0 cuando esté cerrada: pasar «[Sin publicar]» del CHANGELOG a `## [1.0.0] - <fecha>` (con sus enlaces de comparación) y crear la etiqueta `v1.0.0` y su release en GitHub.

## Errores abiertos (revisión del 2026-10-20)

- [ ] **IPv6 en el sandbox:** la red `takedownhq-sandbox` no tiene IPv6, así que «¿Sigue en línea?» da por caídos los dominios que solo tienen AAAA. Hay que habilitar IPv6 en la red y añadir `ip6tables` al cortafuegos.
- [ ] **Hosting:** algunos bloques IPv6 de RIPE dan como organización un *maintainer* con el prefijo delante (`MNT-GOOG-PROD`), que el filtro de `…-MNT` no reconoce. Sale como un hosting distinto en las vías (visto en `drive.google.com`).
- [ ] `settings_service.get()` hace commit dentro de otras transacciones mientras no existe la fila.
- [ ] El lanzador no responde si el cuerpo JSON no es un objeto.
- [ ] El contexto por defecto de `DirectEgressContext` confirma sin preguntar.
- [ ] La búsqueda `q` no escapa `%` ni `_`.
- [ ] El cierre de ejecuciones huérfanas supone que solo hay un worker.
- [ ] Unificar «Sin comprobar» y «Sin comprobar nunca».
- [ ] `tests/test_bulk.py:127` usa `Result.tuples()`, que SQLAlchemy 2.1 marca como obsoleto.

## Tests que faltan

- [ ] `capture/`: runner, lanzador y cortafuegos.
- [ ] Frontend (no tiene ningún test).
- [ ] La decisión de `liveness.run`.

## Alta masiva de activos

- [ ] Alta por texto pegado (un activo por línea), con vista previa (`dry_run`) y alta parcial. El diseño está cerrado en CLAUDE.md → «Pendiente».
- [ ] Más adelante, el alta por CSV.

## IOCs

- [ ] **Envío directo a MISP y OpenCTI** (PLAN 2.2). **Bloqueado** hasta que haya una instancia para probar; entonces, URL y clave en `.env`.
- [ ] Exportar una selección de IOCs, no solo con filtros.

## Fuentes de pago (fuera del plan en curso)

- [ ] Infraestructura relacionada con fuentes de pago: SecurityTrails, Validin, relaciones de VirusTotal y DNS pasivo de CIRCL (solo para miembros). Se añadirían como proveedores conectables de la etapa 4.2 cuando haya clave.
- [ ] Si el uso pasa a ser comercial: Google Web Risk en lugar de Safe Browsing, y revisar las condiciones de VirusTotal.

## Restos de herramientas ya hechas

- [ ] `reputation`: lanzarla al enviar un caso a una lista de bloqueo (hoy, al pasar a «Solicitado», cada 24 h).
- [ ] `wayback`: poder anexar la copia de archive.org a un caso como evidencia externa (hoy está en «Detalles» y en la ejecución).
- [ ] Dominios parecidos: palabras de marca del cliente (etapa 3.3) y variantes con ellas.

- [ ] `download`: WeTransfer (necesita su API), descargas que lanza una página por JavaScript y probar la conversión de Google Drive con un enlace real.
- [ ] `liveness`: reutilizar la detección de cambios de `web` cuando hay capturas (PLAN 1.1).

## Motor de vías

- [ ] Si un registrador está en el catálogo solo por nombre y WHOIS descubre su IANA ID, ofrecer añadirlo a su ficha.
- [ ] Agrupar por ASN, y no por nombre, las IPs cuyo proveedor no está en el catálogo.
- [ ] Revisar la lógica para el resto de tipos de activo (RRSS, apps…). Las URLs entran en el plan; ver la detección de plataforma.
- [ ] Decidir si la migración `0008` debe dejar el catálogo vacío en instalaciones nuevas.
- [ ] Habilitar más tipos de activo (RRSS, apps, anuncios, mensajería…).

## Usuarios, más adelante

- [ ] MFA.
- [ ] SSO / LDAP.
- [ ] Tokens de API para integraciones.
- [ ] Limpiar periódicamente las sesiones caducadas (hoy se borran al hacer login).
- [ ] Decidir cuánto tiempo se guarda el registro de auditoría.
