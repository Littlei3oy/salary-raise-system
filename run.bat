@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================
echo  Salary Raise System
echo ============================================
echo.

call "%~dp0_setup_venv.bat"
if errorlevel 1 (
    pause
    exit /b 1
)
echo.

REM ---- check whether an instance is already running on this port ----
REM (e.g. user double-clicked run.bat again without noticing the old window
REM  is still open). If the old one is still healthy, REUSE it - just open
REM another browser tab and exit - instead of killing it or failing to bind
REM the port. Only kill it if it's a stale/unresponsive leftover (e.g. the
REM window was closed with the X button last time, leaving a dead process
REM holding the port).
set "APP_PORT=8781"
set "ARGS=%*"
echo !ARGS! | findstr /C:"--port" >nul
if not errorlevel 1 (
    for %%A in (!ARGS!) do (
        set "_PREV=!_CUR!"
        set "_CUR=%%A"
        if "!_PREV!"=="--port" set "APP_PORT=!_CUR!"
    )
)
set "EXISTING_PID="
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /R ":%APP_PORT% .*LISTENING"') do (
    if not defined EXISTING_PID set "EXISTING_PID=%%P"
)
if defined EXISTING_PID (
    set "IS_ALIVE="
    for /f %%R in ('curl -s -o nul -w "%%{http_code}" --max-time 2 "http://127.0.0.1:%APP_PORT%/" 2^>nul') do set "IS_ALIVE=%%R"
    if "!IS_ALIVE!"=="200" (
        echo [i] Already running on port %APP_PORT% ^(PID !EXISTING_PID!^) - reusing it.
        start "" "http://127.0.0.1:%APP_PORT%/"
        exit /b 0
    ) else (
        echo [i] Found a leftover ^(unresponsive^) instance on port %APP_PORT% ^(PID !EXISTING_PID!^) - stopping it...
        taskkill /F /PID !EXISTING_PID! >nul 2>nul
        timeout /t 1 /nobreak >nul
    )
)

echo ============================================
echo  Opening browser at http://127.0.0.1:%APP_PORT%
echo  The server will stop automatically when you close the browser tab.
echo  This window will close on its own when the program stops.
echo ============================================
echo.

set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
"%VENV_PY%" main.py %*
set EXITCODE=%errorlevel%

if "%EXITCODE%"=="0" exit
echo.
echo [!] The program stopped with error code %EXITCODE%
pause
exit /b %EXITCODE%
