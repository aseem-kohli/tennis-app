@echo off
rem Deploy the demo to Azure and open the agent in the ai.azure.com playground:
rem   1. MCP server -> Container App; recreated if stop-foundry removed it
rem   2. agent      -> Foundry hosted agent, pointed at that MCP server
rem Names come from scripts\config.env.
setlocal
for %%i in ("%~dp0..") do set "ROOT=%%~fi\"
for /f "usebackq eol=# tokens=1,* delims==" %%a in ("%~dp0config.env") do set "%%a=%%b"

call az containerapp show -n %MCP_APP_NAME% -g %RESOURCE_GROUP% >nul 2>&1
if errorlevel 1 goto create

echo == 1/2 Deploying the MCP server
cd /d "%ROOT%src\tennis-booking-mcp"
call azd deploy --no-prompt || exit /b 1
goto agent

:create
echo == 1/2 Creating the MCP server Container App
set "ACR="
set "ENV="
for /f "delims=" %%i in ('az acr list -g %RESOURCE_GROUP% --query "[0].name" -o tsv') do set "ACR=%%i"
for /f "delims=" %%i in ('az containerapp env list -g %RESOURCE_GROUP% --query "[0].name" -o tsv') do set "ENV=%%i"
if not defined ACR goto nosetup
if not defined ENV goto nosetup
call az acr build -r %ACR% -t %MCP_APP_NAME%:latest --platform linux/amd64 "%ROOT%src\tennis-booking-mcp" -o none || exit /b 1
call az containerapp create -n %MCP_APP_NAME% -g %RESOURCE_GROUP% --environment %ENV% --image %ACR%.azurecr.io/%MCP_APP_NAME%:latest --registry-server %ACR%.azurecr.io --registry-identity system --ingress external --target-port 8000 --min-replicas 1 --max-replicas 1 --cpu %MCP_CPU% --memory %MCP_MEMORY% --tags azd-service-name=tennis-booking-mcp -o none || exit /b 1

:agent
set "FQDN="
for /f "delims=" %%i in ('az containerapp show -n %MCP_APP_NAME% -g %RESOURCE_GROUP% --query properties.configuration.ingress.fqdn -o tsv') do set "FQDN=%%i"
if not defined FQDN (
  echo Could not find Container App %MCP_APP_NAME% in %RESOURCE_GROUP%.
  exit /b 1
)

echo == 2/2 Deploying the agent (MCP: https://%FQDN%/mcp)
cd /d "%ROOT%src\tennis-agent"
call azd env set TENNIS_MCP_URL "https://%FQDN%/mcp" || exit /b 1
call azd deploy --no-prompt || exit /b 1

set "URL="
for /f "tokens=2,*" %%a in ('azd ai agent show %AGENT_NAME% --no-prompt ^| findstr /b /c:"Playground URL"') do set "URL=%%b"
echo.
echo Playground: %URL%
if defined URL start "" "%URL%"
exit /b 0

:nosetup
echo No container registry or Container Apps environment in %RESOURCE_GROUP%. See README.md (first-time setup).
exit /b 1
