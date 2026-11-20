# syntax=docker/dockerfile:1

# ---- Build stage: resolve and install locked dependencies with uv ----------
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Install dependencies first so this layer is cached until the lockfile changes.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project

# Then install the project itself (non-editable) into the same virtualenv.
COPY src/ src/
RUN uv sync --locked --no-dev --no-editable

# ---- Runtime stage: just Python + the prebuilt virtualenv ------------------
FROM python:3.13-slim

# Run as a non-root user.
RUN groupadd --gid 1001 app \
    && useradd --uid 1001 --gid 1001 --create-home --shell /usr/sbin/nologin app

COPY --from=builder --chown=app:app /app/.venv /app/.venv

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

USER app

# Configuration comes from environment variables (see README.md).
CMD ["holmesbot"]
