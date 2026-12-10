#!/bin/sh
# Day 18: runs once, when the database volume is created. Creates the dashboard's read-only login role.
# It gets SELECT on llm_usage only (granted by the llm_usage migration); no access to users or tickets.
set -eu
if [ -z "${GRAFANA_DB_PASSWORD:-}" ]; then
  echo "GRAFANA_DB_PASSWORD is empty: no dashboard reader role created."
  exit 0
fi
psql -v ON_ERROR_STOP=1 -v pw="$GRAFANA_DB_PASSWORD" --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE ROLE grafana_reader LOGIN PASSWORD :'pw' NOSUPERUSER NOCREATEDB NOCREATEROLE;
SQL
echo "Dashboard reader role created."
