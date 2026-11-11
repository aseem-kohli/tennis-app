#!/usr/bin/env bash
# Deploy the demo to Azure and open the agent in the ai.azure.com playground:
#   1. MCP server -> Container App; recreated if stop-foundry removed it
#   2. agent      -> Foundry hosted agent, pointed at that MCP server
# Names come from scripts/config.env.
set -euo pipefail
SCRIPTS="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$SCRIPTS/.." && pwd)"
set -a; . "$SCRIPTS/config.env"; set +a

if az containerapp show -n "$MCP_APP_NAME" -g "$RESOURCE_GROUP" >/dev/null 2>&1; then
  echo "== 1/2 Deploying the MCP server"
  (cd "$ROOT/src/tennis-booking-mcp" && azd deploy --no-prompt)
else
  echo "== 1/2 Creating the MCP server Container App"
  ACR="$(az acr list -g "$RESOURCE_GROUP" --query "[0].name" -o tsv)"
  ENV="$(az containerapp env list -g "$RESOURCE_GROUP" --query "[0].name" -o tsv)"
  if [ -z "$ACR" ] || [ -z "$ENV" ]; then
    echo "No container registry or Container Apps environment in $RESOURCE_GROUP. See README.md (first-time setup)." >&2
    exit 1
  fi
  az acr build -r "$ACR" -t "$MCP_APP_NAME:latest" --platform linux/amd64 "$ROOT/src/tennis-booking-mcp" -o none
  az containerapp create -n "$MCP_APP_NAME" -g "$RESOURCE_GROUP" --environment "$ENV" \
    --image "$ACR.azurecr.io/$MCP_APP_NAME:latest" --registry-server "$ACR.azurecr.io" --registry-identity system \
    --ingress external --target-port 8000 --min-replicas 1 --max-replicas 1 \
    --cpu "$MCP_CPU" --memory "$MCP_MEMORY" --tags azd-service-name=tennis-booking-mcp -o none
fi

FQDN="$(az containerapp show -n "$MCP_APP_NAME" -g "$RESOURCE_GROUP" --query properties.configuration.ingress.fqdn -o tsv)"
if [ -z "$FQDN" ]; then echo "Could not find Container App $MCP_APP_NAME in $RESOURCE_GROUP." >&2; exit 1; fi

echo "== 2/2 Deploying the agent (MCP: https://$FQDN/mcp)"
cd "$ROOT/src/tennis-agent"
azd env set TENNIS_MCP_URL "https://$FQDN/mcp"
azd deploy --no-prompt

URL="$(azd ai agent show "$AGENT_NAME" --no-prompt | awk '/^Playground URL/ {print $3}')"
echo
echo "Playground: $URL"
if [ -n "$URL" ]; then
  if command -v open >/dev/null; then open "$URL"; elif command -v xdg-open >/dev/null; then xdg-open "$URL"; fi
fi
