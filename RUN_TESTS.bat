@echo off
REM SQUBECK tests for Windows: the same checks GitHub runs on every push. Double-click, or run .\RUN_TESTS.bat
REM Run START_SERVER.bat once first, so .venv exists.
setlocal
cd /d "%~dp0"
set "VENV_PY=.venv\Scripts\python.exe"
if not exist "%VENV_PY%" (
  echo [SQUBECK] .venv not found. Run START_SERVER.bat once, stop it with Ctrl+C, then run this file again.
  pause & exit /b 1
)
echo [SQUBECK] Installing test tools (first run takes a few minutes)...
"%VENV_PY%" -m pip install --disable-pip-version-check -q -r requirements-dev.txt || (echo [SQUBECK] Install failed & pause & exit /b 1)
echo [SQUBECK] Running tests...
"%VENV_PY%" -m pytest -q
if errorlevel 1 (
  echo.
  echo [SQUBECK] Some tests FAILED. Do not push or deploy; send the output above for a fix.
) else (
  echo.
  echo [SQUBECK] All tests passed. Safe to push to GitHub.
)
pause
