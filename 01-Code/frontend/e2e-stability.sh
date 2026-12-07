#!/usr/bin/env bash
# Day 16: runs the whole Playwright suite N times in a row (default 3), each with a fresh database,
# its own HTML/JSON report and console log. No retries are configured: a flaky test fails a run.
# Usage: ./e2e-stability.sh <output dir> [runs]
set -u
cd "$(dirname "$0")"
out="$1"; runs="${2:-3}"; mkdir -p "$out"
for i in $(seq 1 "$runs"); do
  dir="$out/run-$i"; mkdir -p "$dir"
  start=$(date +%s)
  E2E_REPORT_DIR="$dir/html-report" npx playwright test --workers=1 --retries=0 > "$dir/console-full.txt" 2>&1
  code=$?
  grep -vE '^\[WebServer\]' "$dir/console-full.txt" > "$dir/console.txt"; rm "$dir/console-full.txt"
  echo "run $i: exit $code, $(( $(date +%s) - start )) s, $(grep -E '^ +[0-9]+ (passed|failed|flaky)' "$dir/console.txt" | tr -s ' ' | tr '\n' ' ')" | tee -a "$out/summary.txt"
done
