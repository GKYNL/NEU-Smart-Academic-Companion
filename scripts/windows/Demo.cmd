@echo off
setlocal
set "NEU_COMPANION_DATA_DIR=%LOCALAPPDATA%\NEUCompanion-Demo"
start "" "%~dp0NEUCompanion\NEUCompanion.exe" --demo
endlocal
