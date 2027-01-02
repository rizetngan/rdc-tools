@echo off
rem Standalone official CLI; intentionally not controlled by RDC Tools.
where npx.cmd >nul 2>nul
if errorlevel 1 (
  echo Node.js 22.12 or newer is required. Install it from https://nodejs.org/.
  exit /b 1
)
call npx.cmd --yes @wonderwhy-er/desktop-commander@latest remote
