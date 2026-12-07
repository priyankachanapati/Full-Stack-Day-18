#!/bin/bash
# Day 17: p95 latency of the knowledge-base endpoints with the real model (hey, 1 uvicorn worker).
# Usage: perf/kb_load_test.sh <out-dir>   (port 8052; temporary database and vector store)
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=$(mkdir -p "$1" && cd "$1" && pwd)
TMP=$(mktemp -d)
export PYTHONPATH=src DATABASE_URL="sqlite:///$TMP/kb.db" KNOWLEDGE_DIR="$TMP/chroma"
export JWT_SECRET=$(openssl rand -hex 32) ACCESS_TOKEN_MINUTES=60 PERF_PASSWORD=$(openssl rand -hex 16)
uv run -q alembic upgrade head >/dev/null 2>&1
TICKET=$(uv run -q python perf/seed_kb.py)
uv run -q uvicorn ticket_api.main:app --port 8052 --log-level warning & PID=$!
trap 'kill $PID 2>/dev/null; rm -rf "$TMP"' EXIT
for _ in $(seq 50); do curl -sf localhost:8052/health >/dev/null && break; sleep 0.2; done
TOKEN=$(curl -sf localhost:8052/token -d username=perf-agent@example.com --data-urlencode "password=$PERF_PASSWORD" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
AUTH="Authorization: Bearer $TOKEN"
{ echo "== reindex (first call loads the model), $(date -u +%FT%TZ)"
  curl -s -w "\nHTTP %{http_code}, %{time_total} s\n" -X POST -H "$AUTH" localhost:8052/knowledge/reindex; } | tee "$OUT/reindex.txt"
SEARCH="http://127.0.0.1:8052/knowledge/search?q=my+remote+access+keeps+cutting+out&limit=3"
SIMILAR="http://127.0.0.1:8052/tickets/$TICKET/similar?limit=3"
for url in "$SEARCH" "$SIMILAR"; do hey -n 20 -c 2 -H "$AUTH" "$url" >/dev/null; done   # warm-up
for pair in "search|$SEARCH" "similar|$SIMILAR"; do
  name=${pair%%|*}; url=${pair#*|}
  { echo "== GET ${url#http://127.0.0.1:8052}  (hey -n 500 -c 10, $(date -u +%FT%TZ))"; hey -n 500 -c 10 -H "$AUTH" "$url"; } > "$OUT/hey-$name.txt"
  grep -E "^==|Requests/sec|Average|50%|95%|99%|\[200\]" "$OUT/hey-$name.txt" | sed 's/^ *//'
done
# Where the time goes: Server-Timing of 50 sequential requests (embed / vector search / database), in ms.
for name in search similar; do
  url=$SEARCH; [ $name = similar ] && url=$SIMILAR
  for _ in $(seq 50); do curl -s -o /dev/null -D - -H "$AUTH" "$url" | grep -i '^server-timing' ; done \
    | python3 -c '
import re,statistics,sys
rows=[dict((k,float(v)) for k,v in re.findall(r"(\w+);dur=([\d.]+)",l)) for l in sys.stdin]
print("'$name' (50 sequential):", ", ".join(f"{k} median {statistics.median(r[k] for r in rows):.1f} ms, max {max(r[k] for r in rows):.1f}" for k in rows[0]))
'
done | tee "$OUT/server-timing.txt"
