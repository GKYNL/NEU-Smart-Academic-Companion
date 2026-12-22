@echo off
setlocal
cd /d "%~dp0"
if defined NEU_PYTHON (
  "%NEU_PYTHON%" scripts\bootstrap.py
  goto done
)
py -3.12 -c "import sys" >nul 2>&1
if not errorlevel 1 (
  py -3.12 scripts\bootstrap.py
  goto done
)
python -c "import sys; assert (3,12) <= sys.version_info < (3,14)" >nul 2>&1
if not errorlevel 1 (
  python scripts\bootstrap.py
  goto done
)
echo Python 3.12-3.13 bulunamadi. Python 3.12 x64 kurun veya hazir Windows paketini acin.
pause
exit /b 1
:done
set "run_result=%errorlevel%"
if not "%run_result%"=="0" pause
endlocal & exit /b %run_result%
