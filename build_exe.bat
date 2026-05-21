@echo off
setlocal EnableExtensions EnableDelayedExpansion
title ASMR Broadcaster - Build EXE (Nuitka)
color 0B

pushd "%~dp0" >nul

echo  ===========================================================
echo               ASMR BROADCASTER  ^|  BUILD EXE
echo  ===========================================================

if exist .venv\Scripts\activate.bat (
    call .venv\Scripts\activate.bat
) else (
    echo  [WARNING] No .venv found - using system Python.
)

echo  [STEP] Ensuring Nuitka + zstandard are installed...
python -m pip install --quiet --disable-pip-version-check nuitka zstandard ordered-set || (
    echo  [ERROR] Could not install build dependencies.
    pause & exit /b 1
)

echo  [STEP] Cleaning previous build artefacts...
if exist build_dist rmdir /S /Q build_dist
if exist main.dist rmdir /S /Q main.dist
if exist main.build rmdir /S /Q main.build

echo  [STEP] Running Nuitka driver script...
python tools\build_exe.py
if errorlevel 1 (
    echo  [ERROR] Nuitka build failed.
    pause & exit /b 1
)

echo  [STEP] Copying runtime assets...
xcopy /E /Y /I assets build_dist\assets >nul 2>nul
xcopy /E /Y /I themes build_dist\themes >nul 2>nul
if exist ffmpeg xcopy /E /Y /I ffmpeg build_dist\ffmpeg >nul 2>nul

echo.
echo  [ OK ] Build complete - see build_dist\ASMR-Broadcaster.exe
pause
exit /b 0
