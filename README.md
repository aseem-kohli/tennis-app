# Basic Hosted Agent (Responses Protocol)

A minimal [Agent Framework](https://github.com/microsoft/agent-framework) agent hosted on Microsoft Foundry using the **Responses protocol**. This sample demonstrates basic request/response interaction and multi-turn conversations.

## How it works

The agent uses `FoundryChatClient` from the Agent Framework and is served via `ResponsesHostServer`, which exposes a REST API compatible with the OpenAI Responses protocol. See [main.py](src/tennis-agent/main.py) for the implementation.

## Deploy this demo

Everything lives in one resource group, `rg-akohli123-tennisapp` (uksouth). The two services are separate azd projects, each with its own `azure.yaml`:

| Folder | What | Hosted on |
|---|---|---|
| [src/tennis-agent](src/tennis-agent/) | The agent (`azure.yaml`, azd environment `tennis-demo`) | Foundry hosted agent, using the existing project `akohli123-tennisapp` and the `gpt-5.4-mini` deployment |
| [src/tennis-booking-mcp](src/tennis-booking-mcp/) | The booking MCP server (`azure.yaml`) | Azure Container App `tennis-booking-mcp` |

**Quick start**: scripts live in [scripts/](scripts/), with a `.sh` (macOS/Linux) and `.bat` (Windows) version of each. Run them from the repo root:

| | Start | Stop |
|---|---|---|
| **Local** | `scripts/run-local.sh`: MCP server on `localhost:8000`, agent on `localhost:8088` | `scripts/stop-local.sh` |
| **Foundry** | `scripts/run-foundry.sh`: deploys both to Azure, then opens the ai.azure.com playground (recreates the MCP Container App if it's missing) | `scripts/stop-foundry.sh`: deletes the agent and the MCP Container App |

Azure names (resource group, Container App, agent) are in [scripts/config.env](scripts/config.env).

The steps below are what the scripts do, plus the one-time setup. Run azd commands from inside the service's folder.

```bash
# 1. MCP server (first time only: create the Container App, registry and environment)
cd src/tennis-booking-mcp
az containerapp up -n tennis-booking-mcp -g rg-akohli123-tennisapp -l uksouth \
  --source . --ingress external --target-port 8000
az containerapp update -n tennis-booking-mcp -g rg-akohli123-tennisapp \
  --min-replicas 1 --max-replicas 1        # bookings are in memory: keep exactly one replica

# Later MCP deploys
azd deploy

# 2. Agent: point it at the MCP server, then deploy
cd ../tennis-agent
azd env set TENNIS_MCP_URL "https://$(az containerapp show -n tennis-booking-mcp \
  -g rg-akohli123-tennisapp --query properties.configuration.ingress.fqdn -o tsv)/mcp"
azd deploy
azd ai agent invoke "Which courts are free at riverside tomorrow evening?"
```

Bookings reset whenever the MCP server restarts or is redeployed. The MCP endpoint is public and unauthenticated, which is fine for a demo.

To remove everything: `az group delete -n rg-akohli123-tennisapp`, then purge the soft-deleted Foundry account with `az cognitiveservices account purge -n akohli123-tennisapp-resource -g rg-akohli123-tennisapp -l uksouth`.

## Option 1: Azure Developer CLI (`azd`)

> In this repo, run the `azd` commands below from `src/tennis-agent`.

### Prerequisites

1. **Azure Developer CLI (`azd`)** — [Install azd](https://learn.microsoft.com/en-us/azure/developer/azure-developer-cli/install-azd)
2. Install the AI agent extension:
   ```bash
   azd ext install microsoft.foundry
   ```
3. Authenticate:
   ```bash
   azd auth login
   ```

### Initialize the agent project

No cloning required. Create a new folder and initialize from the manifest:

```bash
mkdir my-basic-agent && cd my-basic-agent

azd ai agent init -m https://github.com/microsoft-foundry/foundry-samples/blob/main/samples/python/hosted-agents/agent-framework/responses/01-basic/azure.yaml
```

Follow the prompts to configure your Foundry project and model deployment. If you don't have an existing Foundry project, `azd ai agent init` will guide you through creating one.

### Provision Azure resources (if needed)

If you don't already have a Foundry project and model deployment:

```bash
azd provision
```

### Run the agent locally

```bash
azd ai agent run
```

The agent host will start on `http://localhost:8088`.

### Invoke the local agent

In a separate terminal, from the project directory:

```bash
azd ai agent invoke --local "Hi"
```

### Deploy to Foundry

Once tested locally, deploy to Microsoft Foundry:

```bash
azd deploy
```

For the full deployment guide, see [Deploy a hosted agent](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/deploy-hosted-agent).

### Invoke the deployed agent

```bash
azd ai agent invoke "Hi"
```

## Option 2: VS Code (Foundry Toolkit)

### Prerequisites

1. **VS Code** with the **[Foundry Toolkit](https://marketplace.visualstudio.com/items?itemName=ms-windows-ai-studio.windows-ai-studio)** extension installed.
2. For debugging Python in VS Code, install the **[Python](https://marketplace.visualstudio.com/items?itemName=ms-python.python)** extension pack.
3. **Python 3.13 or later** and [uv](https://docs.astral.sh/uv/getting-started/installation/) installed outside the project virtual environment.

### Set up the Python virtual environment

- Create and synchronize the locked environment:

  ```bash
   uv sync --frozen
  ```
- Open the Command Palette (`Ctrl+Shift+P`), run **Python: Select Interpreter**, and select the `.venv` created by uv.

### Run and debug the agent

Press **F5** to start the agent. The agent starts and the **Agent Inspector** opens automatically. Chat with the agent in the Inspector.

### Or run manually, then open the Inspector

1. Set the required environment variables and sign in to Azure with the Azure CLI (`az login`).
2. Start the agent: `uv run --no-sync python main.py` (listens on `http://localhost:8088`).
3. Command Palette (`Ctrl+Shift+P`) → **Foundry Toolkit: Open Agent Inspector**, then send a message to test.

### Deploy to Foundry

1. Open the Command Palette (`Ctrl+Shift+P`) and run **Foundry Toolkit: Deploy Hosted Agent**. The extension opens a **Deploy Hosted Agent** wizard and reads `agent.yaml` to auto-populate settings.
2. If prompted, complete **Foundry Project Setup** to select subscription and project.
3. On the **Basics** tab, choose deployment method (**Code** or **Container**) and confirm the agent name.
4. On **Review + Deploy**, confirm runtime details, pick **CPU and Memory** size, and click **Deploy**.
5. After deployment, invoke the agent in the Agent Playground and stream live logs from the **Logs** tab.

## Next steps

- [Quickstart: Create a hosted agent](https://learn.microsoft.com/en-us/azure/foundry/agents/quickstarts/quickstart-hosted-agent) — end-to-end walkthrough using `azd`
- [Tool catalog](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/tool-catalog) — browse available tools to extend your agent (Bing Search, Azure AI Search, file search, code interpreter, and more)
- [Manage hosted agents](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/manage-hosted-agent) — monitor and manage deployed agents
- [Add tools to your agent](../02-tools/) — sample with local tool functions
- [Use Foundry Toolbox](../04-foundry-toolbox/) — sample with Azure Foundry Toolbox integration
