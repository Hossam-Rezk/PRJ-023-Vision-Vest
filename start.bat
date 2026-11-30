@echo off
rem start.bat - starts the Vision Vest laptop program. Runs setup.bat first if it was never run.
rem   start.bat              normal run (Pico + camera over Wi-Fi)
rem   start.bat --demo       try it with no hardware
rem   start.bat --mute       no voice      start.bat --no-window   no dashboard window
setlocal
cd /d "%~dp0"
if not exist ".venv\setup.done" (
  echo  Setup has not finished yet. Starting setup.bat first ...
  call "%~dp0setup.bat"
)
if not exist ".venv\Scripts\python.exe" exit /b 1
".venv\Scripts\python.exe" laptop\app.py %*
echo.
pause
