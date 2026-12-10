#!/bin/sh
# Day 18: creates 01-Code/.env with random secrets for Docker Compose. Never overwrites an existing file.
# The file is git-ignored and excluded from both Docker build contexts. Values are not printed.
set -eu
cd "$(dirname "$0")/.."
if [ -e .env ]; then
  echo ".env already exists; nothing changed (move it away first to create new secrets)."
  exit 0
fi
secret() { python3 -c "import secrets; print(secrets.token_hex($1))"; }
umask 077
cat > .env <<ENV
# Created by deploy/init-env.sh on $(date -u +%Y-%m-%d). Keep private; never commit.
POSTGRES_DB=tickets
POSTGRES_USER=tickets
POSTGRES_PASSWORD=$(secret 24)
JWT_SECRET=$(secret 32)
GRAFANA_ADMIN_PASSWORD=$(secret 16)
GRAFANA_DB_PASSWORD=$(secret 16)
# Used only by the seed command in the runbook (demo users).
SEED_PASSWORD=$(secret 12)
# Optional: real AI triage, chat and agent. Paste the key after = (no quotes). Empty = manual triage only.
GROQ_API_KEY=
# Traces go to the Jaeger container of the observability profile. Empty = tracing off.
OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318
ENV
echo "Created .env (mode 600) with new random secrets."
