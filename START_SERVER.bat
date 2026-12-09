@echo off
REM SQUBECK local server for Windows. Run from the project folder.
setlocal
cd /d "%~dp0"
where python >nul 2>nul || (echo Python 3.12+ is required: https://www.python.org/downloads/ & pause & exit /b 1)
if not exist .venv (
  echo Creating virtual environment...
  python -m venv .venv || (echo Could not create .venv & pause & exit /b 1)
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt || (echo Dependency install failed & pause & exit /b 1)
if not exist .env copy .env.example .env >nul
if not exist storage mkdir storage
REM backend/config.py reads .env itself, so no variables need to be set here.
python -m alembic upgrade head || (echo Database migration failed & pause & exit /b 1)
echo.
echo SQUBECK is starting on http://localhost:8000  (Ctrl+C to stop)
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
