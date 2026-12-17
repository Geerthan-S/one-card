# One Card web app. Build: docker build -t one-card .   Run: docker run -p 8000:8000 --env-file .env -v onecard-data:/data one-card
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app

# Dependencies first, exactly as locked in uv.lock, without test tools.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY onecard ./onecard
COPY results.json results_grouping.json ./

# The database lives on a persistent volume mounted at /data.
ENV DB_PATH=/data/onecard.sqlite3
RUN mkdir -p /data

EXPOSE 8000
# One process only: the database is SQLite and the login lockout is kept in memory.
# Proxy headers let the app see https and the visitor's address behind the host's proxy.
CMD ["sh", "-c", "exec /app/.venv/bin/uvicorn onecard.app:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
