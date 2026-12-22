FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl gettext-base nginx-light \
  && rm -f /etc/nginx/sites-enabled/default && ln -sf /dev/stdout /var/log/nginx/access.log \
  && ln -sf /dev/stderr /var/log/nginx/error.log && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Upstream pins Python ==3.14.10, so uv fetches its own interpreter. Empty FCC_VERSION installs the latest release.
ARG FCC_VERSION=
ENV UV_TOOL_DIR=/opt/uv-tools UV_TOOL_BIN_DIR=/usr/local/bin UV_PYTHON_INSTALL_DIR=/opt/uv-python
RUN uv tool install --python 3.14.10 "free-claude-code${FCC_VERSION:+==$FCC_VERSION}"

# Upstream keeps all state in ~/.fcc. HOME=/data puts it on the volume.
ENV HOME=/data HOST=0.0.0.0 PORT=8082 FCC_OPEN_BROWSER=false
WORKDIR /data
COPY nginx.conf.template /etc/nginx/fcc.conf.template
# A bad nginx config fails the build instead of the running service.
RUN envsubst '${SERVICE_FRAME_ANCESTORS}' < /etc/nginx/fcc.conf.template > /etc/nginx/conf.d/default.conf && nginx -t
COPY start.sh /usr/local/bin/start.sh
EXPOSE 80
CMD ["bash", "/usr/local/bin/start.sh"]
