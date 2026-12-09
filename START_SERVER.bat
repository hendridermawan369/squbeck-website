@echo off
REM SQUBECK local server for Windows. Double-click, or run .\START_SERVER.bat from PowerShell.
REM Uses the Python inside .venv directly, so it does not depend on activation or on the global pip.
setlocal
cd /d "%~dp0"

if not exist "backend\main.py" (
  echo [SQUBECK] Run this file from the project folder that contains backend\ and frontend\.
  pause & exit /b 1
)

set "PYEXE=python"
where python >nul 2>nul || set "PYEXE=py -3"
%PYEXE% -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>nul || (
  echo [SQUBECK] Python 3.12 or newer is required: https://www.python.org/downloads/
  pause & exit /b 1
)

set "VENV_PY=.venv\Scripts\python.exe"
if exist ".venv" if not exist "%VENV_PY%" (
  echo [SQUBECK] Found an incomplete .venv folder. Recreating it...
  rmdir /s /q ".venv"
)
if not exist "%VENV_PY%" (
  echo [SQUBECK] Creating virtual environment...
  %PYEXE% -m venv .venv || (echo [SQUBECK] Could not create .venv & pause & exit /b 1)
)

"%VENV_PY%" -m pip --version >nul 2>nul || (
  echo [SQUBECK] Repairing pip inside .venv...
  "%VENV_PY%" -m ensurepip --upgrade || (echo [SQUBECK] pip could not be installed in .venv & pause & exit /b 1)
)

echo [SQUBECK] Installing dependencies (first run takes a few minutes)...
"%VENV_PY%" -m pip install --disable-pip-version-check -q -r requirements.txt || (
  echo [SQUBECK] Dependency install failed. See the message above.
  pause & exit /b 1
)

if not exist ".env" copy ".env.example" ".env" >nul
if not exist "storage" mkdir "storage"

"%VENV_PY%" -m alembic upgrade head || (echo [SQUBECK] Database migration failed & pause & exit /b 1)

echo.
echo [SQUBECK] Starting on http://localhost:8000   (press Ctrl+C to stop)
"%VENV_PY%" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
pause
