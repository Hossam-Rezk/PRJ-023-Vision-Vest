@echo off
rem setup.bat - ONE-TIME setup of everything. Double-click it (needs internet, 15-30 min the first time).
rem   1. makes a Python environment (.venv) and installs the packages
rem   2. asks the Wi-Fi name and password once
rem   3. firewall rule, AI model download, voice test
rem   4. copies the firmware onto the Pico 2 W (installs MicroPython if the Pico is new)
rem   5. builds and uploads the camera sketch onto the ESP32-S3-CAM
rem Run one step again:  setup.bat wifi, pico, esp32, model, firewall, voice or test-pico
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto :deps

set "PY="
for %%V in (3.12 3.11 3.13 3.10) do (
  if not defined PY (py -%%V -c "import sys" >nul 2>nul && set "PY=py -%%V")
)
if not defined PY (where python >nul 2>nul && set "PY=python")
if not defined PY goto :nopython

echo.
echo  Preparing the Python environment ...
%PY% -m venv .venv
if errorlevel 1 goto :nopython

:deps
fc /b requirements.txt ".venv\requirements.installed" >nul 2>nul
if not errorlevel 1 goto :run
echo  Installing Python packages (the AI part is large: 5-15 minutes the first time) ...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q --upgrade pip
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :pipfail
copy /y requirements.txt ".venv\requirements.installed" >nul

:run
".venv\Scripts\python.exe" laptop\setup_tool.py %*
echo.
pause
exit /b

:nopython
echo.
echo  Python 3.10 - 3.13 is needed. Install Python 3.12 from https://www.python.org/downloads/
echo  (tick "Add python.exe to PATH" in the installer), then run setup.bat again.
echo.
pause
exit /b 1

:pipfail
echo.
echo  Installing the packages failed. Check the internet connection and run setup.bat again.
echo.
pause
exit /b 1
