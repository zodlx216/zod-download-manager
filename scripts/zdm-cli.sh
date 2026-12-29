#!/usr/bin/env bash
# ZOD Download Manager — Shell CLI Controller (start, stop, status, add, clear, show)
set -euo pipefail

SCRIPT_PATH="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "${BASH_SOURCE[0]}")"
ROOT_DIR="$(cd "$(dirname "$SCRIPT_PATH")/.." && pwd)"
DATA_DIR="${ZDM_DATA_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/ZDM}"
RUNNING_FILE="$DATA_DIR/running"

read_session() {
  if [[ ! -f "$RUNNING_FILE" ]]; then
    echo "ZDM is not running (missing $RUNNING_FILE)" >&2
    return 1
  fi
  read -r ZDM_HOST ZDM_TOKEN < "$RUNNING_FILE" || true
  if [[ -z "${ZDM_HOST:-}" || -z "${ZDM_TOKEN:-}" ]]; then
    echo "Invalid session file: $RUNNING_FILE" >&2
    return 1
  fi
}

api_post() {
  local endpoint="$1"
  local body="${2-}"
  if [[ -z "$body" ]]; then
    body='{}'
  fi
  read_session
  curl --noproxy '*' -fsS -X POST "http://${ZDM_HOST}/api/${endpoint}" \
    -H "X-Token: ${ZDM_TOKEN}" \
    -H "Content-Type: application/json" \
    --data "$body"
}

case "${1:-help}" in
  start)
    shift || true
    exec python3 "$ROOT_DIR/backend-python/server.py" --data "$DATA_DIR" "$@"
    ;;
  status)
    api_post "state" | python3 -m json.tool
    ;;
  add)
    url="${2:-}"
    if [[ -z "$url" ]]; then
      echo "Usage: $0 add <http(s)://url> [folder]" >&2
      exit 2
    fi
    folder="${3:-}"
    payload="$(python3 -c 'import json,sys; print(json.dumps({"urls": sys.argv[1], "folder": sys.argv[2]}))' "$url" "$folder")"
    api_post "add" "$payload" >/dev/null
    echo "Queued: $url"
    ;;
  clear)
    api_post "clear"
    echo
    ;;
  show)
    api_post "show" >/dev/null
    echo "Requested ZDM window."
    ;;
  stop)
    api_post "exit" >/dev/null
    echo "Stopped ZDM."
    ;;
  *)
    cat <<EOF
ZOD Download Manager CLI (Polyglot Edition)
Usage:
  $0 start [--no-window]      Start the local ZDM daemon
  $0 status                   Print live JSON state of downloads
  $0 add <url> [folder]       Queue a new download URL
  $0 clear                    Clear completed downloads from history
  $0 show                     Open the ZDM browser window
  $0 stop                     Gracefully shut down ZDM
EOF
    ;;
esac
