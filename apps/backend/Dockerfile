# Builds the backend: the REST API and /mcp. The build context is this folder, apps/backend.
FROM python:3.12-slim

# uv is one file, so it is copied out of its own image instead of being installed.
COPY --from=ghcr.io/astral-sh/uv:0.12.13 /uv /bin/uv

WORKDIR /app

# Dependencies come before the code, so a code change reuses this layer and builds faster.
COPY pyproject.toml uv.lock ./
# --frozen installs exactly what uv.lock says. --no-dev leaves out pytest and ruff.
RUN uv sync --frozen --no-dev

COPY app ./app

# The app does not run as root.
RUN useradd appuser
USER appuser

EXPOSE 8000

# One process: the Eval Token limit is counted in memory, so a second would double it.
# 0.0.0.0 accepts connections from outside the container.
CMD ["/app/.venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
