# Cortafuegos de la red de captura: aplica reglas iptables en el host (network_mode: host,
# NET_ADMIN). Ver firewall.sh.
FROM alpine:3.22

RUN apk add --no-cache iptables ip6tables

COPY firewall.sh /firewall.sh
RUN chmod +x /firewall.sh

ENTRYPOINT ["/firewall.sh"]
