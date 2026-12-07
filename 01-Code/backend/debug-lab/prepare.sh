#!/bin/bash
# Day 17: a fresh debug database (seed data) and backend/.env.debug for the VS Code launch configuration.
# The password is random and only written to the git-ignored .env.debug; the database lives in debug-lab/data/.
set -euo pipefail
cd "$(dirname "$0")/.."
rm -f debug-lab/data/debug.db; mkdir -p debug-lab/data
{
  echo "JWT_SECRET=$(openssl rand -hex 32)"
  echo "DATABASE_URL=sqlite:///$(pwd)/debug-lab/data/debug.db"
  echo "SEED_PASSWORD=$(openssl rand -hex 12)"
  echo "ACCESS_TOKEN_MINUTES=120"
} > .env.debug
chmod 600 .env.debug
set -a; source .env.debug; set +a
PYTHONPATH=src uv run -q alembic upgrade head >/dev/null 2>&1
PYTHONPATH=src uv run -q python -m ticket_api.seed
echo "Debug database ready: debug-lab/data/debug.db (users asha/ben/chen@example.com, password in .env.debug)"
