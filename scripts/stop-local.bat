@echo off
rem Stop the locally running demo (started with scripts\run-local.bat):
rem   MCP server on port 8000, agent on port 8088
setlocal
call :stopport 8088 "Agent"
call :stopport 8000 "MCP server"
rem Close the MCP server window that run-local.bat opened, if it is still there.
taskkill /fi "WINDOWTITLE eq Tennis MCP server*" /t /f >nul 2>&1
exit /b 0

:stopport
set "FOUND="
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:":%~1 .*LISTENING"') do (
  taskkill /pid %%p /t /f >nul 2>&1
  set "FOUND=1"
)
if defined FOUND (echo %~2 ^(port %~1^): stopped) else (echo %~2 ^(port %~1^): not running)
exit /b 0
