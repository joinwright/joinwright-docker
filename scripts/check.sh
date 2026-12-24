#!/usr/bin/env bash
# Every check, in one command. CI runs this too.
set -euo pipefail
cd "$(dirname "$0")/.."

uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov
uv run python scripts/update_showcase.py --check
