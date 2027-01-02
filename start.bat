@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
  start "" ".venv\Scripts\pythonw.exe" "%~dp0rdc_gui.pyw"
  exit /b 0
)
where pyw >nul 2>nul
if %errorlevel% equ 0 (
  start "" pyw -3 "%~dp0rdc_gui.pyw"
  exit /b 0
)
where pythonw >nul 2>nul
if %errorlevel% equ 0 (
  start "" pythonw "%~dp0rdc_gui.pyw"
  exit /b 0
)
echo Python not found. Download the packaged Windows app or install Python 3.11+.
exit /b 1
