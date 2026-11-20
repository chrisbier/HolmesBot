#!/usr/bin/env bash
# Run every check that must pass before committing: lint, format, types, tests.
# Usage: scripts/check.sh [--fix]   (--fix auto-formats and fixes lint first)
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "${1:-}" == "--fix" ]]; then
    uv run ruff format .
    uv run ruff check --fix . || true  # remaining issues are reported below
fi

uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
