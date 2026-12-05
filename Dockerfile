# syntax=docker/dockerfile:1
FROM node:24-bookworm-slim AS frontend-build
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.11.16 AS uv

FROM scratch AS chemical-components
ADD https://files.wwpdb.org/pub/pdb/data/monomers/components.cif.gz /components.cif.gz

FROM python:3.13-slim-trixie AS runtime
LABEL org.opencontainers.image.source="https://github.com/Franklin7023/ProtInsight"
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_PROJECT_ENVIRONMENT=/opt/protinsight \
    PROTINSIGHT_DB_PATH=/data/protinsight.sqlite3 \
    PROTINSIGHT_WEB_ROOT=/app/web \
    UVICORN_HOST=0.0.0.0 \
    UVICORN_PORT=8000 \
    PATH="/opt/protinsight/bin:${PATH}"

RUN --mount=type=cache,target=/var/lib/apt/lists \
    apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates dssp \
    && apt-get clean \
    && groupadd --gid 10001 protinsight \
    && useradd --uid 10001 --gid protinsight --no-create-home protinsight \
    && install -d -o protinsight -g protinsight /data

# Debian's libcifpp package includes the schemas but needs the CCD to read PDB coordinates.
RUN --mount=from=chemical-components,source=/components.cif.gz,target=/tmp/components.cif.gz \
    gzip -dc /tmp/components.cif.gz > /usr/share/libcifpp/components.cif

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=from=uv,source=/uv,target=/bin/uv \
    uv sync --locked --no-dev --no-cache --python /usr/local/bin/python
COPY backend/app ./app
COPY --from=frontend-build /build/frontend/dist /app/web
COPY LICENSE /app/LICENSE

USER protinsight
VOLUME ["/data"]
EXPOSE 8000
CMD ["uvicorn", "app.main:app"]
