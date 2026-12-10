#!/bin/sh
# Day 18: check the configuration (names only, never values), run the migrations, then start the API.
set -eu
python -c "from ticket_api import config; config.validate()"
if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
  alembic upgrade head
fi
# No uvicorn access log: it prints the full URL with the query string; the app logs one JSON line per
# request with the route template instead.
exec uvicorn ticket_api.main:app --host 0.0.0.0 --port 8000 --no-access-log \
  --proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}" "$@"
