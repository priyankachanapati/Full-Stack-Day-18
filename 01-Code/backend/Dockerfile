# syntax=docker/dockerfile:1.7
# Day 18: Ticket API image. Two stages: the build stage has uv and creates the virtual environment from the
# lock file; the runtime stage gets only the environment, the code and the embedding model. No uv, no build
# tools, no tests, no secrets. Runs as an unprivileged user.

ARG PYTHON_IMAGE=python:3.12-slim-bookworm

FROM ${PYTHON_IMAGE} AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
# Dependencies first (only the lock file and pyproject): this layer is reused until they change.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-dev --no-install-project
# The knowledge base model (all-MiniLM-L6-v2, ~80 MB) is downloaded once at build time, so the container
# works offline and the first request is not slow. BAKE_EMBEDDING_MODEL=0 skips it (KNOWLEDGE_ENABLED=0).
ARG BAKE_EMBEDDING_MODEL=1
RUN mkdir -p /models && if [ "$BAKE_EMBEDDING_MODEL" = "1" ]; then \
      HOME=/models /app/.venv/bin/python -c "from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2 as M; M(preferred_providers=['CPUExecutionProvider'])(['warm up'])" \
      && rm -f /models/.cache/chroma/onnx_models/*/onnx.tar.gz; \
    fi \
 && mkdir -p /models/.cache/chroma
# (the 83 MB archive is removed after extraction: ChromaDB only checks the extracted files)

FROM ${PYTHON_IMAGE} AS runtime
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --home-dir /home/app --create-home --shell /usr/sbin/nologin app
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY --from=build --chown=app:app /models/.cache/chroma /home/app/.cache/chroma
COPY alembic.ini ./
COPY migrations ./migrations
COPY src ./src
COPY --chmod=0755 docker/entrypoint.sh /app/entrypoint.sh
RUN mkdir -p /app/data && chown app:app /app/data
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOME=/home/app \
    KNOWLEDGE_DIR=/app/data/knowledge-db
USER app
EXPOSE 8000
# Readiness, including the database check (Docker marks the container unhealthy after 3 failures).
HEALTHCHECK --interval=10s --timeout=4s --start-period=40s --retries=3 \
  CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).status == 200 else 1)"]
ENTRYPOINT ["/app/entrypoint.sh"]
