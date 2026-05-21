@echo off
setlocal EnableExtensions EnableDelayedExpansion
title ASMR Broadcaster
color 0D

set "ROOT=%~dp0"
pushd "%ROOT%" >nul

REM ---------------- Mode parsing -------------------------------------
set "SAFE="
set "DEBUG="
set "HEADLESS="
:parse
if "%~1"=="" goto :launch
if /I "%~1"=="--safe-mode" set "SAFE=--safe-mode"
if /I "%~1"=="--debug" set "DEBUG=--debug"
if /I "%~1"=="--headless" set "HEADLESS=--headless"
shift
goto :parse

:launch
echo.
echo  ===========================================================
echo                 ASMR BROADCASTER  ^|  STARTING
echo  ===========================================================
echo  [INFO] Working directory: %CD%

REM ---------------- venv activation ----------------------------------
if exist .venv\Scripts\activate.bat (
    call .venv\Scripts\activate.bat
    echo  [ OK ] Virtual environment activated.
) else (
    echo  [WARNING] .venv not found - running with system Python.
    echo            Run setup.bat first for an isolated environment.
)

REM ---------------- dependency check ---------------------------------
python -c "import PySide6, sqlalchemy" >nul 2>nul
if errorlevel 1 (
    echo  [INSTALLING] Required modules missing - installing...
    python -m pip install --quiet --disable-pip-version-check -r requirements.txt || (
        echo  [ERROR] Dependency install failed. Run setup.bat manually.
        pause & exit /b 1
    )
)

REM ---------------- FFmpeg check -------------------------------------
where ffmpeg >nul 2>nul
if errorlevel 1 (
    if exist ffmpeg\bin\ffmpeg.exe (
        set "PATH=%CD%\ffmpeg\bin;%PATH%"
        echo  [ OK ] Using bundled FFmpeg at ffmpeg\bin\
    ) else (
        echo  [WARNING] FFmpeg not detected. Use the FFmpeg Manager page to install.
    )
) else (
    echo  [ OK ] System FFmpeg detected.
)

REM ---------------- launch loop with crash auto-restart --------------
set "ATTEMPTS=0"
:run
set /A ATTEMPTS+=1
echo  [INFO] Launch attempt !ATTEMPTS!  (Ctrl+C to abort)
python main.py %SAFE% %DEBUG% %HEADLESS%
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" (
    echo  [INFO] Application exited cleanly.
    goto :done
)
echo  [ERROR] Application exited with code %RC% - restarting in 5 seconds...
timeout /t 5 /nobreak >nul
if !ATTEMPTS! GEQ 5 (
    echo  [FATAL] Too many crashes - aborting.
    goto :done
)
goto :run

:done
echo.
echo  ===========================================================
echo                 ASMR BROADCASTER  ^|  STOPPED
echo  ===========================================================
pause
exit /b 0
