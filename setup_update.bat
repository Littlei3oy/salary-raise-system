@echo off
REM One-time setup: link this folder to GitHub so the "update" button in the app works.
REM Your data in the "data" folder is NOT touched (it is ignored by git).
cd /d "%~dp0"
where git >nul 2>nul
if errorlevel 1 (
  echo [ERROR] git is not installed. Install it from https://git-scm.com then run this file again.
  pause
  exit /b 1
)
if exist ".git" (
  echo [i] This folder is already linked to GitHub. Use the update button in the app.
  pause
  exit /b 0
)
echo Linking this folder to https://github.com/Littlei3oy/salary-raise-system ...
echo (a GitHub sign-in window may appear the first time - sign in as Littlei3oy)
git init -q -b main
git remote add origin https://github.com/Littlei3oy/salary-raise-system.git
git fetch origin main
if errorlevel 1 (
  echo [ERROR] Could not download from GitHub. Check internet / GitHub sign-in, then run again.
  rmdir /s /q .git
  pause
  exit /b 1
)
git reset -q --hard origin/main
git branch -q -u origin/main
if exist srs-git.tgz del /q srs-git.tgz
echo.
echo [OK] Done. Now open the program with run.bat - from now on just press the update button.
pause
