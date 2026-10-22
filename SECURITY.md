# Política de seguridad

TakedownHQ visita sitios maliciosos en contenedores aislados y guarda datos sensibles (evidencias, configuración del VPS de salida, cuentas de usuario). Agradecemos cualquier informe que ayude a mantenerla segura.

## Versiones con soporte

Solo se corrigen fallos de seguridad en la última versión publicada y en la rama `main`.

## Cómo informar de una vulnerabilidad

**No abras un issue público.** Usa el reporte privado de GitHub:

1. Ve a la pestaña **Security** del repositorio.
2. Pulsa **Report a vulnerability**.

Incluye, si puedes:

- Qué componente se ve afectado (backend, worker, lanzador o imagen de captura, cortafuegos del sandbox, frontend).
- Pasos para reproducirlo, o una prueba de concepto.
- El impacto que crees que tiene (p. ej. salir del sandbox, llegar a una IP privada, fuga de la IP del servidor, saltarse permisos o la visibilidad por cliente, leer secretos).
- La versión o el commit en el que lo has visto.

## Qué esperar

- Acuse de recibo en un plazo de **7 días**.
- Una primera valoración y, si se confirma, un plan de corrección en un plazo de **30 días**.
- Te avisaremos cuando se publique el arreglo y, si quieres, te citaremos en el aviso.

Pedimos que no publiques los detalles hasta que haya un arreglo disponible o hayan pasado 90 días desde el informe, lo que ocurra antes.

## Alcance

Nos interesan especialmente:

- Salidas del sandbox de capturas o formas de alcanzar desde él redes privadas, el host, la base de datos, Redis o la API.
- Ejecuciones que contacten con un objetivo desde la IP del servidor sin el permiso expreso que exige la aplicación, o que no fallen cuando el túnel del VPS cae.
- Saltos de autenticación, permisos o visibilidad por cliente.
- Lectura de secretos (configuración del VPS, sesiones, contraseñas).
- Contenido de las evidencias o capturas que llegue a ejecutarse en el navegador del analista.

Fuera de alcance:

- Despliegues que publican Postgres, Redis o la aplicación directamente en Internet en contra de lo indicado en el README.
- Vulnerabilidades de los sitios maliciosos que se analizan.
- Ataques que requieren acceso de administrador al servidor o al daemon de Docker.
