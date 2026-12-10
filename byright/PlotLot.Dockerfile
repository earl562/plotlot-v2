# Build from repository root using this file's dedicated default-deny context filter.
FROM node:24.23.0-bookworm-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f AS node
FROM node AS dependencies
WORKDIR /build
ENV CI=true
RUN npm install --global --ignore-scripts pnpm@10.23.0 && test "$(pnpm --version)" = 10.23.0
COPY byright/ ./

FROM dependencies AS compiled
RUN pnpm install --frozen-lockfile --ignore-scripts && pnpm exec tsc -b packages/workflows

FROM dependencies AS engine
RUN pnpm install --prod --frozen-lockfile --ignore-scripts
COPY --from=compiled /build/packages/ /compiled/
RUN set -eu; mkdir -p /runtime; cp -a node_modules /runtime/; \
    for name in contracts data domain evidence workflows; do \
      dest=/runtime/packages/$name; mkdir -p "$dest"; \
      cp -a "packages/$name/package.json" "/compiled/$name/dist" "$dest/"; \
      if test -d "packages/$name/node_modules"; then cp -a "packages/$name/node_modules" "$dest/"; fi; \
    done; \
    mkdir -p /runtime/packages/contracts/src/generated; \
    cp packages/contracts/src/generated/openapi.json /runtime/packages/contracts/src/generated/; \
    cp -a packages/data/migrations /runtime/packages/data/

FROM ghcr.io/astral-sh/uv:0.11.7@sha256:240fb85ab0f263ef12f492d8476aa3a2e4e1e333f7d67fbdd923d00a506a516a AS uv
FROM python:3.12.13-slim-bookworm@sha256:4766d8b510c428e595d74b9cc5bbb2fae8e26316fffb4adc89908d79aacd58a2 AS python
FROM python AS host
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app/plotlot
COPY plotlot/pyproject.toml plotlot/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --extra mlflow
COPY plotlot/src/ src/
# Install the host editable at its final source path, without re-resolving runtime dependencies.
# Hatchling and its editable-build dependencies aren't covered by the application lock.
RUN printf '%s\n' 'hatchling==1.33.0' 'editables==0.6' 'packaging==26.4' \
    'pathspec==1.1.1' 'pluggy==1.7.0' 'tomlkit==0.15.3' 'trove-classifiers==2026.9.21.13' \
    > /tmp/plotlot-build-constraints && \
    uv pip install --python .venv/bin/python --no-deps --build-constraints /tmp/plotlot-build-constraints --editable .

FROM python AS runtime
WORKDIR /app/plotlot
COPY --from=host /app/plotlot/.venv .venv/
COPY --from=host /app/plotlot/src src/
COPY plotlot/alembic.ini ./
COPY plotlot/alembic/ alembic/
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=engine /runtime/ /app/byright/
ENV PATH="/app/plotlot/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    PLOTLOT_BYRIGHT_LOCAL_RUNNER=0 BYRIGHT_PBC_PARCEL_LIVE=0 AUTH_ENABLED=true
RUN useradd --create-home appuser && mkdir mlruns && chown appuser:appuser mlruns && node --version
USER appuser
EXPOSE 8000
CMD ["sh","-c","exec uvicorn plotlot.api.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
