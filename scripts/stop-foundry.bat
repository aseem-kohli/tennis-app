@echo off
rem Undeploy the demo from Azure so nothing runs between demos:
rem   1. deletes the Foundry hosted agent (all versions)
rem   2. deletes the MCP server Container App
rem Keeps the Foundry project, model deployments, container registry and Container Apps
rem environment, so scripts\run-foundry.bat can bring everything back.
setlocal
for %%i in ("%~dp0..") do set "ROOT=%%~fi\"
for /f "usebackq eol=# tokens=1,* delims==" %%a in ("%~dp0config.env") do set "%%a=%%b"

echo == 1/2 Deleting the agent from Foundry
cd /d "%ROOT%src\tennis-agent"
call azd ai agent delete %AGENT_NAME% --force --no-prompt || echo    (agent not found or already deleted)

echo == 2/2 Deleting the MCP Container App
call az containerapp show -n %MCP_APP_NAME% -g %RESOURCE_GROUP% >nul 2>&1
if errorlevel 1 (
  echo    ^(Container App not found or already deleted^)
) else (
  call az containerapp delete -n %MCP_APP_NAME% -g %RESOURCE_GROUP% --yes || exit /b 1
)

echo Done. Run scripts\run-foundry.bat to deploy again.
