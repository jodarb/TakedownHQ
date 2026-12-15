#!/bin/sh
# Healthcheck de la pasarela: sana = una petición HTTPS real sale por ella (prueba el túnel o el
# proxy de verdad, no solo que los procesos estén vivos). Si falla, dice por qué en una línea: el
# lanzador la muestra como motivo («VPS · no disponible», «Probar conexión»).
url=https://cloudflare.com/cdn-cgi/trace
curl -fsS -o /dev/null --max-time 12 -x http://127.0.0.1:8888 "$url" 2>/dev/null && exit 0

# Modo, host y puerto (sin secretos), escritos por gateway.sh al arrancar.
. /tmp/gw/target 2>/dev/null || { echo "La pasarela no ha arrancado"; exit 1; }
case "$mode" in
  socks5)
    if ! nc -z -w 5 "$host" "$port" 2>/dev/null; then
      echo "No se puede conectar con el proxy $host:$port (¿host, puerto o cortafuegos?)"
    elif [ "$auth" = 1 ]; then
      echo "El proxy $host:$port responde pero no deja salir (¿usuario o contraseña incorrectos?)"
    else
      echo "El proxy $host:$port responde pero no deja salir"
    fi
    ;;
  ssh)
    last=$(grep -v '^$' /tmp/gw/ssh.log 2>/dev/null | tail -n 1)
    if [ -n "$last" ]; then
      echo "La sesión SSH con $host:$port no está activa: $last"
    elif ! nc -z -w 5 "$host" "$port" 2>/dev/null; then
      echo "No se puede conectar con $host:$port (¿host, puerto o cortafuegos?)"
    else
      echo "La sesión SSH con $host:$port está activa pero no deja salir (¿AllowTcpForwarding?)"
    fi
    ;;
esac
exit 1
