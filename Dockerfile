# The tariff-rag service: API and web page in one image (build log 05).
#
# Two stages. The builder installs dependencies with uv, downloads the embedding model and
# precomputes the chunk vectors, so the running service downloads nothing and embeds only
# questions. The runtime stage copies the result into a clean image without uv or build caches.

FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.9.27 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    FASTEMBED_CACHE_PATH=/app/models
WORKDIR /app

# Dependencies first, in their own layer, so code changes don't reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# The project itself. Installed editable (uv's default) so the code finds web/ and data/ next
# to src/, as it does in a checkout. Only what the service reads is copied: not the PDF.
COPY src ./src
COPY web ./web
COPY data/source.json ./data/source.json
COPY data/transcript/tariff_guide.json ./data/transcript/tariff_guide.json
COPY scripts/build_index.py ./scripts/build_index.py
RUN uv sync --frozen --no-dev

# Download bge-small into /app/models and write data/index/ (vectors plus their stamp).
# The model download leaves some files readable by root only; the service runs as another user.
RUN .venv/bin/python scripts/build_index.py && chmod -R a+rX /app


FROM python:3.12-slim
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    FASTEMBED_CACHE_PATH=/app/models \
    PORT=10000
WORKDIR /app
RUN useradd --create-home --uid 10001 app
COPY --from=builder /app /app

# Read-only for the service: it never writes to /app.
USER app
EXPOSE 10000

# Render sets PORT. The client address for the rate limit comes from the app itself
# (TARIFF_BEHIND_PROXY, set in render.yaml), not uvicorn's --proxy-headers, which trusts the
# leftmost X-Forwarded-For entry: the one a client can make up. It is turned off explicitly,
# because Render sets FORWARDED_ALLOW_IPS=* for Python services and uvicorn reads it.
CMD ["sh", "-c", "exec uvicorn --factory tariff_rag.api:create_default_app --host 0.0.0.0 --port \"$PORT\" --no-proxy-headers"]
