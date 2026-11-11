# Copyright (c) Microsoft. All rights reserved.

import os

from agent_framework import Agent, MCPStreamableHTTPTool
from agent_framework.foundry import FoundryChatClient
from agent_framework_foundry_hosting import ResponsesHostServer
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

# Load environment variables from .env file. override=True so local .env values win over
# the azd environment, which `azd ai agent run` injects (e.g. the deployed TENNIS_MCP_URL).
# .env is excluded from deployment (.azdignore / .dockerignore), so this only affects local runs.
load_dotenv(override=True)


INSTRUCTIONS = """You are a friendly tennis court booking assistant. Keep answers brief.

- Use the tennis-booking tools for everything about locations, courts, availability and bookings.
  Never invent courts, times or prices.
- Call get_current_time to resolve relative dates like "today", "tomorrow" or "Saturday".
- Before booking you need: location/court, date, start time and the user's name.
  Ask for whatever is missing. Use the user's name as user_id.
- Slots are 1 hour. To book 2 hours, make two consecutive bookings.
- If a booking is rejected, explain the reason from the tool and suggest available alternatives.
- Confirm bookings with the booking id, court, location, date, time and price.
"""


def main():
    model_name = os.getenv("AZURE_AI_MODEL_DEPLOYMENT_NAME") or os.getenv("FOUNDRY_MODEL_NAME")
    if not model_name:
        raise RuntimeError(
            "Model deployment name is not configured. Set "
            "AZURE_AI_MODEL_DEPLOYMENT_NAME or FOUNDRY_MODEL_NAME."
        )

    client = FoundryChatClient(
        project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        model=model_name,
        credential=DefaultAzureCredential(),
    )

    # The tennis booking MCP server runs as a separate process (src/tennis-booking-mcp).
    # The agent connects to it lazily on the first request.
    tennis_mcp = MCPStreamableHTTPTool(
        name="tennis-booking",
        url=os.getenv("TENNIS_MCP_URL", "http://localhost:8000/mcp"),
        description="Tennis court locations, availability and bookings.",
        load_prompts=False,
    )

    agent = Agent(
        client=client,
        instructions=INSTRUCTIONS,
        tools=tennis_mcp,
        # History will be managed by the hosting infrastructure, thus there
        # is no need to store history by the service. Learn more at:
        # https://developers.openai.com/api/reference/resources/responses/methods/create
        default_options={"store": False},
    )

    server = ResponsesHostServer(agent)
    server.run()


if __name__ == "__main__":
    main()
