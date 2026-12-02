@echo off
setlocal
cd /d "%~dp0"
title Building Multicram

rem ---- 1. find a working Python (py launcher, python, python3, or a fresh per-user install)
set "PY="
where py >nul 2>nul
if not errorlevel 1 (
  py -3 --version >nul 2>nul
  if not errorlevel 1 set "PY=py -3"
)
if defined PY goto :havepy
python --version >nul 2>nul
if not errorlevel 1 set "PY=python"
if defined PY goto :havepy
python3 --version >nul 2>nul
if not errorlevel 1 set "PY=python3"
if defined PY goto :havepy
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if defined PY goto :havepy

echo Python isn't installed on this PC. It's only needed to build Multicram.exe once.
echo.
where winget >nul 2>nul
if errorlevel 1 goto :manualpython
choice /c YN /m "Install Python 3.12 now (just for your user account, takes about a minute)"
if errorlevel 2 goto :manualpython
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
  set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
  goto :havepy
)
echo.
echo Python was installed but this window can't see it yet.
echo Close this window and double-click build_windows.bat again.
goto :end_fail

:manualpython
echo Install Python 3.12 from https://www.python.org/downloads/
echo IMPORTANT: on the first installer screen, tick "Add python.exe to PATH".
echo Then double-click build_windows.bat again.
goto :end_fail

:havepy
echo Using Python:
%PY% --version
echo.

rem ---- 2. build tools (pywebview is optional: without it Multicram opens in your browser)
echo Installing build tools...
%PY% -m pip install --upgrade pip >nul 2>nul
%PY% -m pip install --upgrade aiohttp pyinstaller
if errorlevel 1 goto :pipfail
%PY% -m pip install --upgrade pywebview
if errorlevel 1 (
  echo.
  echo Note: pywebview didn't install on this Python version. Multicram will still work,
  echo it just opens in your web browser instead of its own window.
  echo For its own window, use Python 3.12.
  echo.
)

rem ---- 3. build
echo Building Multicram.exe ...
%PY% -m PyInstaller --noconfirm --onefile --windowed --name Multicram --paths . --paths guest multicram.py
if errorlevel 1 goto :buildfail
echo.
echo Done: dist\Multicram.exe  (the same file for host and guest)
explorer dist
pause
exit /b 0

:pipfail
echo.
echo Couldn't install the build tools. Check your internet connection and try again.
goto :end_fail
:buildfail
echo.
echo The build failed. Screenshot the error above and send it over.
:end_fail
pause
exit /b 1
