# Pasarela de salida por SSH o SOCKS5: alternativa a gluetun (WireGuard) para el contenedor
# `takedownhq-vps`. Expone el mismo proxy HTTP en :8888 (Privoxy) y lo reenvía a un SOCKS5: el de
# un túnel `ssh -D` a tu VPS (modo ssh) o un servidor SOCKS5 (modo socks5). La crea el lanzador
# (capture/launcher) bajo demanda; ver gateway.sh.
FROM alpine:3.22

RUN apk add --no-cache openssh-client-default privoxy curl \
    && adduser -D -H -h /tmp -s /sbin/nologin gw \
    && chmod -R a+rX /etc/privoxy

COPY gateway.sh health.sh /
RUN chmod 755 /gateway.sh /health.sh

USER gw
WORKDIR /tmp
EXPOSE 8888

# Sano = una petición HTTPS real sale por la pasarela; si no, health.sh dice por qué.
HEALTHCHECK --interval=30s --timeout=40s --start-period=60s --start-interval=3s --retries=2 \
    CMD ["/health.sh"]

ENTRYPOINT ["/gateway.sh"]
