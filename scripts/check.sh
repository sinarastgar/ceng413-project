#!/usr/bin/env bash
# Run every quality gate locally, in the same order as the CI pipeline.
# Usage: ./scripts/check.sh   (after: source .venv/bin/activate)
set -euo pipefail
cd "$(dirname "$0")/.."

step() { printf '\n==> %s\n' "$1"; }

step "Lint (ruff)"
ruff check .

step "Unit tests (pytest)"
pytest -q

step "SAST (bandit)"
bandit -r app wsgi.py gunicorn.conf.py -ll -q

step "Dependencies (pip-audit)"
pip-audit -r requirements.txt

step "Secrets (detect-secrets)"
git ls-files -z | xargs -0 detect-secrets-hook --baseline .secrets.baseline

printf '\nAll quality gates passed.\n'
