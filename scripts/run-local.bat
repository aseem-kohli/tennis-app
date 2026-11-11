@echo off
rem Run the demo on this machine:
rem   MCP server -> http://localhost:8000/mcp  (in its own window)
rem   agent      -> http://localhost:8088      (settings from src\tennis-agent\.env)
rem Stop both with scripts\stop-local.bat.
setlocal
for %%i in ("%~dp0..") do set "ROOT=%%~fi\"

rem Free ports 8000/8088 in case a previous run is still alive (otherwise: "Address already in use").
call "%~dp0stop-local.bat" >nul

echo Starting the MCP server...
start "Tennis MCP server" cmd /k "cd /d "%ROOT%src\tennis-booking-mcp" && uv sync -q && uv run python server.py"

set /a TRIES=0
:wait
curl -s -o nul http://127.0.0.1:8000/mcp && goto ready
set /a TRIES+=1
if %TRIES% geq 60 (
  echo MCP server did not start. Check the "Tennis MCP server" window.
  exit /b 1
)
timeout /t 1 /nobreak >nul
goto wait

:ready
echo Starting the agent on http://localhost:8088 ...
echo Test it from another terminal:  cd src\tennis-agent ^&^& azd ai agent invoke --local "Which courts are free tomorrow?"
cd /d "%ROOT%src\tennis-agent"
uv sync -q || exit /b 1
rem With no App Insights configured, OpenTelemetry dumps every trace as JSON to the console. Turn it off locally.
set "OTEL_SDK_DISABLED=true"
uv run python main.py
