#!/usr/bin/env bash
# Undeploy the demo from Azure so nothing runs between demos:
#   1. deletes the Foundry hosted agent (all versions)
#   2. deletes the MCP server Container App
# Keeps the Foundry project, model deployments, container registry and Container Apps
# environment, so scripts/run-foundry.sh can bring everything back.
set -euo pipefail
SCRIPTS="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$SCRIPTS/.." && pwd)"
set -a; . "$SCRIPTS/config.env"; set +a

echo "== 1/2 Deleting the agent from Foundry"
(cd "$ROOT/src/tennis-agent" && azd ai agent delete "$AGENT_NAME" --force --no-prompt) \
  || echo "   (agent not found or already deleted)"

echo "== 2/2 Deleting the MCP Container App"
if az containerapp show -n "$MCP_APP_NAME" -g "$RESOURCE_GROUP" >/dev/null 2>&1; then
  az containerapp delete -n "$MCP_APP_NAME" -g "$RESOURCE_GROUP" --yes
else
  echo "   (Container App not found or already deleted)"
fi

echo "Done. Run scripts/run-foundry.sh to deploy again."
