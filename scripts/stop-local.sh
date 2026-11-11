#!/usr/bin/env bash
# Stop the locally running demo (started with scripts/run-local.sh):
#   MCP server on port 8000, agent on port 8088, Agent Inspector on port 8087
set -uo pipefail

stop_port() {
  local port=$1 name=$2 pids
  pids="$(lsof -ti tcp:"$port" -sTCP:LISTEN 2>/dev/null || true)"
  if [ -z "$pids" ]; then
    echo "$name (port $port): not running"
    return
  fi
  kill $pids 2>/dev/null || true
  for _ in 1 2 3 4 5; do
    sleep 1
    lsof -ti tcp:"$port" -sTCP:LISTEN >/dev/null 2>&1 || { echo "$name (port $port): stopped"; return; }
  done
  kill -9 $pids 2>/dev/null || true
  echo "$name (port $port): force-stopped"
}

stop_port 8087 "Agent Inspector"
stop_port 8088 "Agent"
stop_port 8000 "MCP server"
