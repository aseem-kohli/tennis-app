#!/usr/bin/env bash
# Run the demo on this machine:
#   MCP server -> http://localhost:8000/mcp
#   agent      -> http://localhost:8088   (settings from src/tennis-agent/.env)
# Ctrl+C (or scripts/stop-local.sh) stops both.
set -euo pipefail
SCRIPTS="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$SCRIPTS/.." && pwd)"
set -a; . "$SCRIPTS/config.env"; set +a

# Free ports 8000/8088 in case a previous run is still alive (otherwise: "Address already in use").
"$SCRIPTS/stop-local.sh" >/dev/null

echo "Starting the MCP server..."
(cd "$ROOT/src/tennis-booking-mcp" && uv sync -q && exec uv run python server.py) &
MCP_PID=$!
trap 'kill $MCP_PID 2>/dev/null || true' EXIT INT TERM

for _ in $(seq 1 60); do
  if curl -s -o /dev/null http://127.0.0.1:8000/mcp; then break; fi
  if ! kill -0 $MCP_PID 2>/dev/null; then echo "MCP server exited." >&2; exit 1; fi
  sleep 1
done

echo "Starting the agent on http://localhost:8088 and the Agent Inspector on http://localhost:8087 ..."
echo "Or test from another terminal:  cd src/tennis-agent && azd ai agent invoke --local \"Which courts are free tomorrow?\""
cd "$ROOT/src/tennis-agent"
uv sync -q
# azd ai agent run uses the agent's own venv and opens the Agent Inspector in the browser.
# Pass --no-client to skip the Inspector.
. .venv/bin/activate
# With no App Insights configured, OpenTelemetry dumps every trace as JSON to the console
# (including harmless 169.254.169.254 Azure-VM probe timeouts). Turn it off locally.
OTEL_SDK_DISABLED=true azd ai agent run tennis-agent "$@"
