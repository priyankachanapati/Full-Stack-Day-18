#!/bin/bash
# Day 17: latency of the slow endpoints with `hey` on a fresh synthetic database.
# Usage: perf/load_test.sh <out-dir> [label]   (port 8050; nothing is written outside <out-dir> and a temp dir)
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=$(mkdir -p "$1" && cd "$1" && pwd); LABEL=${2:-run}
TMP=$(mktemp -d)
export PYTHONPATH=src DATABASE_URL="sqlite:///$TMP/perf.db" JWT_SECRET=$(openssl rand -hex 32) ACCESS_TOKEN_MINUTES=60
export PERF_PASSWORD=$(openssl rand -hex 16)   # throwaway, never printed
uv run -q alembic upgrade head >/dev/null 2>&1
SEED=$(uv run -q python perf/seed_perf.py); echo "$SEED" | tee "$OUT/$LABEL-seed.txt"
TICKET=${SEED##*: }
uv run -q python perf/count_queries.py "$TICKET" | tee "$OUT/$LABEL-sql-statements.txt"
uv run -q uvicorn ticket_api.main:app --port 8050 --log-level warning & PID=$!
trap 'kill $PID 2>/dev/null; rm -rf "$TMP"' EXIT
for _ in $(seq 50); do curl -sf localhost:8050/health >/dev/null && break; sleep 0.2; done
TOKEN=$(curl -sf localhost:8050/token -d username=perf-agent@example.com --data-urlencode "password=$PERF_PASSWORD" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
for path in "/tickets?limit=100" "/tickets/$TICKET/comments" "/dashboard"; do
  name=$(echo "$path" | tr -c 'a-z0-9' '-' | sed 's/-*$//;s/^-*//')
  hey -n 20 -c 2 -H "Authorization: Bearer $TOKEN" "http://127.0.0.1:8050$path" >/dev/null   # warm-up
  { echo "== $LABEL: GET $path  (hey -n 500 -c 10, $(date -u +%FT%TZ))"
    hey -n 500 -c 10 -H "Authorization: Bearer $TOKEN" "http://127.0.0.1:8050$path"; } > "$OUT/$LABEL-$name.txt"
  grep -E "^==|Requests/sec|Average|95%|99%|\[200\]" "$OUT/$LABEL-$name.txt" | sed 's/^ *//'
done
