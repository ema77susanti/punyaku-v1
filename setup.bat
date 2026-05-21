@echo off
setlocal EnableDelayedExpansion EnableExtensions
title ASMR Broadcaster - Setup
color 0D

REM ===================================================================
REM   ASMR Broadcaster - one-shot Windows setup script.
REM   Verifies Python, creates a local venv, installs requirements,
REM   downloads FFmpeg, initialises the database, and creates folders.
REM ===================================================================

set "ROOT=%~dp0"
pushd "%ROOT%" >nul

call :HEADER
echo.

REM ---------------- Python check -------------------------------------
call :STEP "Checking Python 3.12+"
where python >nul 2>nul
if errorlevel 1 (
    call :FAIL "Python is not installed or not in PATH."
    echo.
    echo  Download Python 3.12+ from https://www.python.org/downloads/
    echo  Then re-run setup.bat.
    pause
    exit /b 1
)
for /f "tokens=2 delims= " %%v in ('python --version 2^>^&1') do set "PYVER=%%v"
echo   Detected Python !PYVER!
for /f "tokens=1,2 delims=." %%a in ("!PYVER!") do (
    if %%a LSS 3 (
        call :FAIL "Python 3.12+ is required. Found %%a.%%b"
        pause & exit /b 1
    )
    if %%a EQU 3 if %%b LSS 12 (
        call :FAIL "Python 3.12+ is required. Found %%a.%%b"
        pause & exit /b 1
    )
)
call :OK

REM ---------------- Virtualenv ---------------------------------------
call :STEP "Creating local virtual environment (.venv)"
if not exist .venv (
    python -m venv .venv || ( call :FAIL "Could not create venv" & pause & exit /b 1 )
)
call .venv\Scripts\activate.bat || ( call :FAIL "Activation failed" & pause & exit /b 1 )
call :OK

REM ---------------- Pip upgrade --------------------------------------
call :STEP "Upgrading pip"
python -m pip install --upgrade pip --disable-pip-version-check >nul
call :OK

REM ---------------- Requirements -------------------------------------
call :STEP "Installing requirements.txt"
python -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    call :FAIL "Some dependencies failed to install."
    echo   Retry once...
    python -m pip install --disable-pip-version-check -r requirements.txt
    if errorlevel 1 (
        echo  See logs for details.
        pause & exit /b 1
    )
)
call :OK

REM ---------------- Directory layout ---------------------------------
call :STEP "Ensuring runtime directories"
for %%D in (logs database config themes assets temp cache backup ffmpeg media thumbnails .secrets) do (
    if not exist "%%D" mkdir "%%D" >nul
)
call :OK

REM ---------------- Database init ------------------------------------
call :STEP "Initialising SQLite database"
python -c "from app.config.paths import ensure_directories; ensure_directories(); from app.database.db import init_db; init_db()" || (
    call :FAIL "Could not initialise database"
    pause & exit /b 1
)
call :OK

REM ---------------- Default config -----------------------------------
call :STEP "Writing default config (idempotent)"
python -c "from app.config.settings import get_settings; get_settings().save()" || (
    call :FAIL "Could not write config"
    pause & exit /b 1
)
call :OK

REM ---------------- FFmpeg detection ---------------------------------
call :STEP "Detecting FFmpeg"
python -c "from app.core.ffmpeg_detector import detect_status; s=detect_status(); print('Installed' if s.installed else 'Missing'); print(s.path or '')"
where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo   [DOWNLOADING] FFmpeg not on PATH - downloading the official static build...
    python -c "from app.services.ffmpeg_manager import FFmpegInstaller; FFmpegInstaller(lambda p: print('   ', p.stage, int(p.percent), '%%', p.message)).install()" || (
        call :FAIL "FFmpeg installation failed."
        pause & exit /b 1
    )
)
call :OK

REM ---------------- Module verification ------------------------------
call :STEP "Verifying critical Python modules"
python -c "import PySide6, sqlalchemy, fastapi, uvicorn, httpx, psutil, watchdog, cryptography; print('modules OK')" || (
    call :FAIL "Module sanity check failed."
    pause & exit /b 1
)
call :OK

echo.
echo   ###############################################################
echo   #                                                             #
echo   #          [ OK ]  ASMR BROADCASTER SETUP COMPLETE            #
echo   #                                                             #
echo   ###############################################################
echo.
choice /C YN /M "Launch ASMR Broadcaster now"
if errorlevel 2 exit /b 0
call run.bat
exit /b 0

REM ====================== helpers ===================================
:HEADER
echo.
echo    .o88b.  .d8888.  d88b.  d8888b.   d8888b.  d8888b.  .d8b.  d8888b.
echo   d8P  Y8  88'  YP  `8P'   88  `8D   88  `8D  88  `8D d8' `8b 88  `8D
echo   8P       `8bo.     88    88oodD'   88oooY'  88oobY' 88ooo88 88   88
echo   8b         `Y8b.   88    88~~~     88~~~b.  88`8b   88~~~88 88   88
echo   Y8b  d8  db   8D db.LP   88        88   8D  88 `88. 88   88 88  .8D
echo    `Y88P'  `8888Y' Y8888P  88        Y8888P'  88   YD YP   YP Y8888D'
echo.
echo                    ASMR BROADCASTER  ^|  24/7 LIVE ENGINE
echo                    -------------------------------------
goto :eof

:STEP
echo  [STEP] %~1...
goto :eof

:OK
echo  [ OK ]
goto :eof

:FAIL
echo  [FAIL] %~1
goto :eof
