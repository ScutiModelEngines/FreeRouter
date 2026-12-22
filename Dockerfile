# The web UI: vite writes it to /app/web. Only that folder reaches the final image.
FROM node:24-slim AS ui
# The version that wrote pnpm-lock.yaml. From npm: pnpm 12 is a native binary, which corepack may not start.
RUN npm install --global pnpm@12.16.1
WORKDIR /app/frontend
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml frontend/.npmrc ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

# The virtual environment, with the project installed in it.
FROM python:3.12-slim AS python
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv
ENV UV_NO_CACHE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.12-slim
ENV DATA_DIR=/data PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
# The service runs as uid 1000: it starts as root only to take over /data, then drops (see __main__.py).
RUN useradd --uid 1000 --no-create-home freerouter && mkdir /data && chown freerouter /data
WORKDIR /app
COPY --from=python /app/.venv ./.venv
COPY --from=ui /app/web ./web
EXPOSE 29659
HEALTHCHECK --interval=30s --timeout=6s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:29659/health', timeout=5)"]
CMD ["python", "-m", "freerouter"]
