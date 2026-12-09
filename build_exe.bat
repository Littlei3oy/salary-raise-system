@echo off
REM Builds a single-file salary-raise-system.exe using PyInstaller.
REM Run this on a Windows machine that has Python 3.10+ installed.
REM This is a DEVELOPER-machine-only step - the .exe it produces is what
REM you hand out to colleagues; they never see this script or need Python.
setlocal
cd /d "%~dp0"

call "%~dp0_setup_venv.bat"
if errorlevel 1 (
    pause
    exit /b 1
)
echo.

echo Installing PyInstaller (build tool only - not needed by end users)...
"%VENV_PY%" -m pip install pyinstaller
if errorlevel 1 (
    echo [ERROR] Failed to install PyInstaller
    pause
    exit /b 1
)
echo.

echo Building salary-raise-system.exe ...
echo This can take a minute or two.
echo.

"%VENV_PY%" -m PyInstaller --onefile --noconsole --name salary-raise-system --icon assets\icon.ico ^
    --add-data "app\web\static;app\web\static" ^
    --hidden-import uvicorn.logging ^
    --hidden-import uvicorn.loops ^
    --hidden-import uvicorn.loops.auto ^
    --hidden-import uvicorn.protocols ^
    --hidden-import uvicorn.protocols.http ^
    --hidden-import uvicorn.protocols.http.auto ^
    --hidden-import uvicorn.protocols.websockets ^
    --hidden-import uvicorn.protocols.websockets.auto ^
    --hidden-import uvicorn.lifespan ^
    --hidden-import uvicorn.lifespan.on ^
    --hidden-import tkinter --hidden-import tkinter.filedialog ^
    main.py

if errorlevel 1 (
    echo.
    echo [ERROR] Build failed - see the error above.
    pause
    exit /b 1
)

echo.
echo ============================================
echo  Build complete: dist\salary-raise-system.exe
echo ============================================
echo Test it by double-clicking dist\salary-raise-system.exe directly,
echo ideally copied into an EMPTY folder first (see README.md).
echo Once you confirm it works (browser opens, features work), you can
echo re-run this script adding --noconsole at the end of the command above
echo to hide the console window for the version you hand out to colleagues.
echo.
echo Opening the dist folder...
start "" explorer.exe "%~dp0dist"
pause
