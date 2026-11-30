#!/usr/bin/env bash
# Everything, end to end: checks, tests, synthetic eval, raw-data demo, web build.
set -euo pipefail
cd "$(dirname "$0")/.."

step() { printf '\n== %s\n' "$1"; }

step "lint + types";          uv run ruff check src tests scripts; uv run mypy src
step "tests (full)";          uv run pytest -q
step "world + cubes";         uv run kf generate --seed 42
step "null calibration";      uv run kf calibrate
step "dev eval (30 worlds)";  uv run kf eval --split dev
step "web gallery";           uv run kf export-demo
step "raw-data demo";         uv run kf demo --regenerate
step "web build";             (cd web && npm ci --no-audit --no-fund && npm run build)
step "done";                  echo "open the demo: cd web && npm run dev"
