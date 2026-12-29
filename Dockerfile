FROM docker.io/library/debian:trixie-slim@sha256:a72b4433de1cf7d6bae0c4cee74d0547f58601a643b3375f070c51600d63b6b2
LABEL org.opencontainers.image.source="https://github.com/soulsteads/soulsteads-agent-home"
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates tini git python3 python3-tomlkit python3-yaml \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 app \
    && useradd --uid 10001 --gid 10001 --home-dir /data/home --no-create-home app \
    && install -d -m 0700 -o 10001 -g 10001 /data /data/home /data/workspace
COPY LICENSE NOTICE /usr/share/doc/soulsteads-agent-home/
COPY soulsteads/ /opt/agent-home/soulsteads/
COPY scripts/container-home /usr/local/bin/soulsteads
RUN chmod -R a+rX /opt/agent-home && chmod 0755 /usr/local/bin/soulsteads
RUN chmod -R a+rX /usr/share/doc/soulsteads-agent-home
ENV HOME=/data/home
USER 10001:10001
WORKDIR /data
STOPSIGNAL SIGTERM
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/soulsteads"]
CMD ["--help"]
