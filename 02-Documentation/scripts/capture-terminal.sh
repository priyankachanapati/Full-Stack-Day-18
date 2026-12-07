#!/bin/bash
# Day 18: genuine Terminal screenshots of a command's real output.
# Usage: capture-terminal.sh <out.png> <title> <command...>
# Opens a NEW Terminal instance (never the session's own), runs the command under a unique window title,
# captures exactly that window (screencapture -l <window id>), then quits only that new Terminal process.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
out=$1; title="$2 $$"; shift 2
script=$(mktemp -t day18cap).command
{
  echo '#!/bin/bash'
  printf 'printf "\\033]0;%s\\007"\n' "$title"
  echo "cd '$PWD'"
  echo "clear"
  printf '%q ' "$@"; echo
  echo 'sleep 120'
} > "$script"
chmod +x "$script"
before=$(pgrep -x Terminal | sort || true)
open -n -g -a Terminal "$script" --args -ApplePersistenceIgnoreState YES
sleep 1
new=$(comm -13 <(echo "$before") <(pgrep -x Terminal | sort) | head -1)
id=""
for _ in $(seq 1 40); do
  id=$(uv run -q --with pyobjc-framework-Quartz python "$HERE/find_window.py" "$title" || true)
  [ -n "$id" ] && break; sleep 0.5
done
[ -n "$id" ] || { echo "window not found"; [ -n "$new" ] && kill "$new"; exit 1; }
sleep "${CAPTURE_DELAY:-6}"
screencapture -x -o -l "$id" "$out"
echo "saved $out (window $id)"
[ -n "$new" ] && kill "$new" || true
rm -f "$script"
