#!/bin/sh
# Pasarela de salida (contenedor `takedownhq-vps` en los modos ssh y socks5).
#
#   TDHQ_MODE=ssh     GW_HOST, GW_PORT, GW_USER, SSH_PRIVATE_KEY_B64, SSH_KNOWN_HOSTS_B64
#                     → `ssh -D 127.0.0.1:1080` al VPS (solo con la clave del servidor indicada)
#   TDHQ_MODE=socks5  GW_HOST, GW_PORT y, opcionales, GW_USER y GW_PASSWORD
#
# En los dos, Privoxy escucha en :8888 (proxy HTTP, el que usan los contenedores de captura) y lo
# reenvía TODO al SOCKS5, que resuelve los nombres en el otro extremo. No hay salida directa: si el
# SOCKS5 no responde, Privoxy devuelve un error (fail-closed). El lanzador ya ha validado los
# valores; aquí se vuelven a comprobar porque acaban en un fichero de configuración.
set -eu
umask 077

fail() { echo "pasarela: $*" >&2; exit 1; }

# only VALOR CARACTERES: no vacío y formado solo por esos caracteres (sets de `tr`). Se mira
# carácter a carácter: grep valida línea a línea y dejaría pasar un salto de línea. El espacio
# final (que no está en ningún conjunto) evita que `$(…)`, que quita los saltos de línea del
# final, los esconda.
only() { [ -n "$1" ] && [ "$(printf '%s ' "$1" | tr -d "$2")" = " " ]; }
# Usuario y contraseña del SOCKS5: ASCII imprimible sin espacios, comentarios (#), barra invertida
# ni los separadores de usuario:contraseña@host de la línea de Privoxy.
safe() {
  only "$1" '!-~' || return 1
  case "$1" in *[@:#\\]*) return 1 ;; esac
}

mode="${TDHQ_MODE:-}"
host="${GW_HOST:-}"
port="${GW_PORT:-}"
{ only "$host" 'A-Za-z0-9._:-' && [ "${#host}" -le 253 ]; } || fail "host no válido"
{ only "$port" '0-9' && [ "${#port}" -le 5 ]; } || fail "puerto no válido"

dir=/tmp/gw
mkdir -p "$dir"
# Para el healthcheck (health.sh): solo modo, host y puerto, nunca secretos.
auth=0
[ -n "${GW_USER:-}" ] && [ "$mode" = socks5 ] && auth=1
printf 'mode=%s\nhost=%s\nport=%s\nauth=%s\n' "$mode" "$host" "$port" "$auth" > "$dir/target"

case "$mode" in
  ssh)
    user="${GW_USER:-}"
    { only "$user" 'A-Za-z0-9._-' && [ "${#user}" -le 64 ] && [ "${user#-}" = "$user" ]; } \
      || fail "usuario no válido"
    printf '%s' "${SSH_PRIVATE_KEY_B64:-}" | base64 -d > "$dir/id" || fail "clave privada no válida"
    # HostKeyAlias: las claves del servidor se comprueban con este alias, sea cual sea el host.
    printf '%s' "${SSH_KNOWN_HOSTS_B64:-}" | base64 -d | sed 's/^/tdhq-vps /' > "$dir/known_hosts" \
      || fail "claves del servidor no válidas"
    [ -s "$dir/known_hosts" ] || fail "faltan las claves del servidor"
    # Se reconecta sola si la sesión cae; mientras tanto el healthcheck falla y no sale nada.
    (
      while :; do
        ssh -N -F /dev/null \
          -D 127.0.0.1:1080 \
          -i "$dir/id" -o IdentitiesOnly=yes -o IdentityAgent=none \
          -o BatchMode=yes -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no \
          -o StrictHostKeyChecking=yes -o HostKeyAlias=tdhq-vps \
          -o UserKnownHostsFile="$dir/known_hosts" -o GlobalKnownHostsFile=/dev/null \
          -o UpdateHostKeys=no -o CheckHostIP=no \
          -o ExitOnForwardFailure=yes -o ConnectTimeout=15 \
          -o ServerAliveInterval=15 -o ServerAliveCountMax=3 \
          -o ControlMaster=no -o ForwardAgent=no -o ForwardX11=no -o ClearAllForwardings=no \
          -p "$port" -l "$user" -- "$host" 2> "$dir/ssh.log" || true
        cat "$dir/ssh.log" >&2
        echo "pasarela: la sesión SSH terminó; se reintenta en 5 s" >&2
        sleep 5
      done
    ) &
    upstream="127.0.0.1:1080"
    ;;
  socks5)
    upstream="$host:$port"
    case "$host" in *:*) upstream="[$host]:$port" ;; esac
    if [ -n "${GW_USER:-}" ]; then
      safe "$GW_USER" || fail "usuario no válido"
      safe "${GW_PASSWORD:-}" || fail "contraseña no válida"
      upstream="$GW_USER:$GW_PASSWORD@$upstream"
    fi
    ;;
  *)
    fail "modo desconocido: $mode"
    ;;
esac

cat > "$dir/privoxy.conf" <<CONF
confdir /etc/privoxy
templdir /etc/privoxy/templates
listen-address 0.0.0.0:8888
# Primero, todo a un destino inexistente; la regla siguiente (la última que coincide manda) lo
# lleva al SOCKS5. Si Privoxy descartara esa regla, no quedaría salida directa: fail-closed.
forward / 127.0.0.1:9
forward-socks5 / $upstream .
toggle 0
enable-remote-toggle 0
enable-remote-http-toggle 0
enable-edit-actions 0
enforce-blocks 0
accept-intercepted-requests 0
allow-cgi-request-crunching 0
split-large-forms 0
keep-alive-timeout 5
socket-timeout 60
max-client-connections 256
debug 8192
CONF
# Ni Privoxy ni los procesos de aquí guardan las credenciales en otro sitio que este tmpfs.
unset GW_PASSWORD SSH_PRIVATE_KEY_B64 || true

exec privoxy --no-daemon "$dir/privoxy.conf"
