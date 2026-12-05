# syntax=docker/dockerfile:1
# https://docs.docker.com/build/buildkit/dockerfile-best-practices/

ARG PYTHON_VERSION=3.14
# the runtime base; a Docker Hub mirror such as mirror.gcr.io/library/python works too
ARG RUNTIME_IMAGE=python:${PYTHON_VERSION}-slim-bookworm

# since 1.5: the console that dkoi serves at /ui
FROM node:22-bookworm-slim AS console
WORKDIR /console
COPY console/package.json console/package-lock.json ./
COPY console/vendor/ ./vendor/
RUN npm ci --ignore-scripts
COPY console/ ./
RUN mkdir -p /src/dkoi
RUN npm run build:ui

FROM ghcr.io/astral-sh/uv:python${PYTHON_VERSION}-bookworm-slim AS builder

# no precompiled bytecode: it would add about 50 MB, and the server imports once at start
ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

WORKDIR /app

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-dev --extra opcua --extra kafka

COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src/ ./src/
COPY --from=console /src/dkoi/ui/ ./src/dkoi/ui/
COPY schemas/ ./schemas/
COPY examples/ ./examples/
COPY jsonschema/ ./jsonschema/

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --extra opcua --extra kafka

FROM ${RUNTIME_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

ARG UID=10001
RUN adduser \
    --disabled-password \
    --gecos "" \
    --home "/nonexistent" \
    --shell "/usr/sbin/nologin" \
    --no-create-home \
    --uid "${UID}" \
    appuser

COPY --from=builder --chown=appuser:appuser /app /app

ENV PATH="/app/.venv/bin:$PATH"

LABEL org.opencontainers.image.source="https://github.com/aidrecabrera/dkoi" \
      org.opencontainers.image.description="dkoi industrial IoT device simulator" \
      org.opencontainers.image.licenses="Apache-2.0"

USER appuser

# REST and WebSocket, Modbus TCP, OPC UA
EXPOSE 8000 5020 4840

# since 1.4: healthy when GET /health answers ok, that is when every transport that connects is up
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import json, sys, urllib.request; r = urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2); sys.exit(json.load(r)['status'] != 'ok')"]

ENTRYPOINT ["dkoi", "serve", "schemas"]
