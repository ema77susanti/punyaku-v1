@echo off
setlocal EnableExtensions EnableDelayedExpansion
title ASMR Broadcaster - Install Requirements
color 0E

pushd "%~dp0" >nul

echo  ===========================================================
echo            ASMR BROADCASTER  ^|  INSTALL REQUIREMENTS
echo  ===========================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo  [ERROR] Python is not on PATH. Install Python 3.12+ first.
    pause & exit /b 1
)

if not exist .venv (
    echo  [INSTALLING] Creating virtual environment...
    python -m venv .venv || ( echo  [ERROR] venv creation failed. & pause & exit /b 1 )
)
call .venv\Scripts\activate.bat

echo  [STEP] Upgrading pip...
python -m pip install --upgrade pip --disable-pip-version-check >nul

echo  [STEP] Purging pip cache...
python -m pip cache purge >nul 2>nul

set "ATTEMPT=0"
:retry
set /A ATTEMPT+=1
echo  [INSTALLING] (attempt !ATTEMPT!) installing requirements.txt...
python -m pip install --disable-pip-version-check -r requirements.txt
if not errorlevel 1 goto :ok
if !ATTEMPT! GEQ 3 (
    echo  [ERROR] Install failed after !ATTEMPT! attempts.
    pause & exit /b 1
)
echo  [WARNING] Retrying...
timeout /t 4 /nobreak >nul
goto :retry

:ok
echo.
echo  [ OK ] All requirements installed successfully.
pause
exit /b 0
