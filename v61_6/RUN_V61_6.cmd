@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set HF_HUB_OFFLINE=1
"..\v60_1\environment\venv\Scripts\python.exe" -m unittest -q test_v616 test_v616_revision
if errorlevel 1 goto finished
"..\v60_1\environment\venv\Scripts\python.exe" -u run_v616.py
:finished
set "V616_EXIT=%ERRORLEVEL%"
echo.
echo V61.6 exit code: %V616_EXIT%
pause
exit /b %V616_EXIT%
