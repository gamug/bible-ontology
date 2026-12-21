#!/usr/bin/env bash
# Reproduce the development environment from a clean checkout (adr-001: Python 3.12 + uv, host-only).
# Run from anywhere: bash scripts/init.sh
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

fail() {
  echo "error: $1" >&2
  echo "recovery: $2" >&2
  exit 1
}

command -v uv >/dev/null 2>&1 || fail "uv is not installed" "install it from https://docs.astral.sh/uv/ and rerun"
command -v git >/dev/null 2>&1 || fail "git is not installed" "install git and rerun"
command -v gitleaks >/dev/null 2>&1 || fail "gitleaks is not installed" "install it from https://github.com/gitleaks/gitleaks and rerun"
[ -f uv.lock ] || fail "uv.lock is missing" "restore it from Git (git checkout -- uv.lock); never regenerate it silently"

echo "Installing locked dependencies (Python $(cat .python-version))..."
uv sync --locked || fail "uv sync --locked failed" "check network access and that uv.lock matches pyproject.toml; run 'uv lock' only through a reviewed change"

if [ ! -f .env ]; then
  echo "note: no .env file. Copy .env.example to .env and set HF_TOKEN only if you will publish. Never commit .env."
fi

echo "Installing git hooks..."
uv run pre-commit install --hook-type pre-commit --hook-type commit-msg

echo "Running baseline checks..."
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
uv run pre-commit run --all-files

echo "Environment ready."
