#!/bin/sh
# Cortafuegos de la red de captura (takedownhq-sandbox, puente «tdhq-sandbox»).
#
# Los contenedores de captura visitan sitios hostiles: una página puede intentar llegar a la red
# local, a los servicios publicados en el host (Postgres, Redis, API) o a los metadatos del
# proveedor. El anti-SSRF del runner (capture/runner/capture.py) no basta: no cubre WebSockets ni
# service workers y es vulnerable a DNS rebinding. Aquí se corta a nivel de red, en el host:
#   - FORWARD (cadena DOCKER-USER): lo que sale del puente hacia destinos no públicos se rechaza;
#   - INPUT: lo que va del puente al propio host se rechaza.
# Solo afecta al tráfico que entra por el puente del sandbox; el resto de redes no se tocan.
#
# Uso: firewall.sh            aplica las reglas y las reaplica cada 30 s (servicio de Compose)
#      firewall.sh check      ¿están puestas? (healthcheck)
set -eu

IFACE="${SANDBOX_IFACE:-tdhq-sandbox}"
CHAIN="TDHQ-SANDBOX"
# CIDR que se permiten aunque no sean públicos (p. ej. un VPS de salida en una red privada),
# separados por espacios. Vacío por defecto.
ALLOW="${SANDBOX_FIREWALL_ALLOW:-}"

V4_BLOCK="0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16 172.16.0.0/12
192.0.0.0/24 192.0.2.0/24 192.168.0.0/16 198.18.0.0/15 198.51.100.0/24 203.0.113.0/24
224.0.0.0/4 240.0.0.0/4"
V6_BLOCK="::/128 ::1/128 ::ffff:0:0/96 64:ff9b::/96 100::/64 2001:db8::/32 fc00::/7 fe80::/10
ff00::/8"

# Cadena donde se engancha la nuestra: DOCKER-USER (la que Docker reserva para reglas propias y
# evalúa antes que las suyas) o, si no existe en esa familia, FORWARD.
hook_chain() {
    if "$1" -S DOCKER-USER >/dev/null 2>&1; then echo DOCKER-USER; else echo FORWARD; fi
}

is_v4() { case "$1" in *.*) return 0 ;; *) return 1 ;; esac; }

apply_family() {
    ipt="$1"
    block="$2"
    hook="$(hook_chain "$ipt")"
    # Cadena propia, rehecha entera en cada pasada (idempotente).
    "$ipt" -N "$CHAIN" 2>/dev/null || true
    "$ipt" -F "$CHAIN"
    for cidr in $ALLOW; do
        if { [ "$ipt" = iptables ] && is_v4 "$cidr"; } || { [ "$ipt" = ip6tables ] && ! is_v4 "$cidr"; }; then
            "$ipt" -A "$CHAIN" -d "$cidr" -j RETURN
        fi
    done
    for cidr in $block; do
        "$ipt" -A "$CHAIN" -d "$cidr" -j REJECT
    done
    # Enganches: el reenvío desde el puente pasa por la cadena; al host, nada.
    "$ipt" -C "$hook" -i "$IFACE" -j "$CHAIN" 2>/dev/null \
        || "$ipt" -I "$hook" 1 -i "$IFACE" -j "$CHAIN"
    "$ipt" -C INPUT -i "$IFACE" -j REJECT 2>/dev/null \
        || "$ipt" -I INPUT 1 -i "$IFACE" -j REJECT
}

check_family() {
    ipt="$1"
    "$ipt" -C "$(hook_chain "$ipt")" -i "$IFACE" -j "$CHAIN" && "$ipt" -C INPUT -i "$IFACE" -j REJECT
}

if [ "${1:-}" = check ]; then
    check_family iptables
    exit 0
fi

echo "Cortafuegos del sandbox sobre el puente $IFACE${ALLOW:+ (permitidos: $ALLOW)}"
while :; do
    # IPv4 es obligatorio: si falla, el servicio cae y el lanzador no arranca (fail-closed).
    apply_family iptables "$V4_BLOCK"
    # IPv6: la red del sandbox no lo tiene activado, pero se cierra igual por si se activa.
    apply_family ip6tables "$V6_BLOCK" 2>/dev/null || echo "Aviso: no se pudieron aplicar las reglas IPv6" >&2
    sleep 30
done
