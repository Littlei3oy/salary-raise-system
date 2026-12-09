@echo off
REM Shared by run.bat and build_exe.bat: makes sure .venv exists and has
REM every dependency this project needs. Not meant to be run directly.
REM Exits 0 with %VENV_PY% set on success, exits 1 on failure.
REM Deliberately NO setlocal here - this runs via "call" from run.bat /
REM build_exe.bat and must leave VENV_PY set in the CALLER's environment.
cd /d "%~dp0"

set "VENV_PY=.venv\Scripts\python.exe"

REM ---- find Python ----
set PY=
for %%P in (py python python3) do (
    if not defined PY (
        where %%P >nul 2>nul
        if not errorlevel 1 (
            %%P -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
            if not errorlevel 1 set PY=%%P
        )
    )
)
if not defined PY (
    echo [ERROR] Python 3.10 or newer was not found.
    echo Download it from https://www.python.org/downloads/
    echo ^(make sure to check "Add Python to PATH" during install^)
    echo.
    exit /b 1
)
echo [OK] Python found

REM ---- create venv if missing ----
if not exist "%VENV_PY%" (
    echo [1/2] Creating virtual environment ^(first run only^)...
    %PY% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create .venv
        exit /b 1
    )
)

REM ---- check dependencies (list every top-level import main.py/app/ needs) ----
"%VENV_PY%" -c "import uvicorn, fastapi, multipart, websockets, openpyxl" >nul 2>nul
if errorlevel 1 (
    echo [1/2] Existing virtual environment is missing dependencies ^(likely from an older version^).
    echo        Removing and recreating it...
    rmdir /s /q .venv
    %PY% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to recreate .venv
        exit /b 1
    )

    echo [2/2] Installing dependencies...
    "%VENV_PY%" -m pip install --upgrade pip >nul 2>nul
    "%VENV_PY%" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies
        exit /b 1
    )
    "%VENV_PY%" -c "import uvicorn, fastapi, multipart, websockets, openpyxl" >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] Installed but some packages still cannot be imported.
        exit /b 1
    )
)
echo [OK] Dependencies ready
exit /b 0
