@echo off
setlocal
cd /d "%~dp0"
if not exist "pyproject.toml" (
  echo This file must be run from the project folder, not from inside a zip archive.
  echo Open D:\Project\plant-performance-analyst in File Explorer and double-click it there.
  pause
  exit /b 1
)
set "REPO=alphakfli/plant-performance-analyst"
echo Push Plant Performance Analyst to GitHub (%REPO%)
echo.
where git >nul 2>&1
if errorlevel 1 (
  echo Git is not installed. Install it from https://git-scm.com/download/win
  echo then run this file again.
  pause
  exit /b 1
)

rem 1. Check for secrets, personal data and real company names before anything leaves this PC
set "PY="
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY ( where py >nul 2>&1 && set "PY=py -3" )
if not defined PY ( where python >nul 2>&1 && set "PY=python" )
if defined PY (
  %PY% scripts\check_sensitive.py
  if errorlevel 1 (
    echo.
    echo Push stopped: fix the items above first before pushing to GitHub.
    pause
    exit /b 1
  )
) else (
  echo Python not found, so the sensitive-data check was skipped. Run install_windows.bat first.
  pause
  exit /b 1
)

rem 2. First run: create the local repository and the first commit
git config --global --add safe.directory "%CD:\=/%" >nul 2>&1
if not exist ".git" (
  git init -b main
  git config user.name >nul 2>&1 || git config user.name "alphakfli"
  git config user.email >nul 2>&1 || git config user.email "alphakfli@users.noreply.github.com"
)
git add -A
git diff --cached --quiet
if errorlevel 1 (
  set "MSG=Plant Performance Analyst: asphalt plant KPIs, downtime, energy, quality and findings"
  set /p "MSG=Commit message (press Enter to use default): "
  call git commit -m "%%MSG%%"
)

rem 3. Push. Only if the repository is missing on GitHub, create it via gh if available and push again
git remote get-url origin >nul 2>&1
if errorlevel 1 (
  git remote add origin https://github.com/%REPO%.git
) else (
  git remote set-url origin https://github.com/%REPO%.git
)
echo A browser window may open to sign in to GitHub. Sign in, then come back here.
git push -u origin main
if not errorlevel 1 goto done
where gh >nul 2>&1
if not errorlevel 1 (
  gh repo create %REPO% --public --description "Asphalt plant performance analysis: KPIs vs target, downtime Pareto and MTBF/MTTR, fuel vs moisture, SPC, costed findings, Excel and Power BI" >nul 2>&1
)
echo.
echo The push did not go through yet. If the message above says "Repository not found":
echo   open https://github.com/new, name it plant-performance-analyst, Public, no README, Create repository.
echo Once the repository exists, press any key to retry the push.
pause
git push -u origin main
if errorlevel 1 (
  echo.
  echo The push did not finish. Check the error message above and verify your GitHub credentials.
  pause
  exit /b 1
)

:done
echo.
echo Done. Your code is on https://github.com/%REPO%
pause
