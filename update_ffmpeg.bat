@echo off
setlocal EnableExtensions EnableDelayedExpansion
title ASMR Broadcaster - Update FFmpeg
color 0A

pushd "%~dp0" >nul

echo  ===========================================================
echo              ASMR BROADCASTER  ^|  UPDATE FFMPEG
echo  ===========================================================

if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat

if exist ffmpeg (
    echo  [STEP] Backing up existing FFmpeg to ffmpeg_backup\...
    if exist ffmpeg_backup rmdir /S /Q ffmpeg_backup
    move ffmpeg ffmpeg_backup >nul
)

echo  [DOWNLOADING] Fetching latest FFmpeg build...
python -c "from app.services.ffmpeg_manager import FFmpegInstaller; FFmpegInstaller(lambda p: print('   ', p.stage, int(p.percent), '%%', p.message)).install()"
if errorlevel 1 (
    echo  [ERROR] Update failed - restoring backup.
    if exist ffmpeg_backup (
        if exist ffmpeg rmdir /S /Q ffmpeg
        move ffmpeg_backup ffmpeg >nul
    )
    pause & exit /b 1
)

echo  [STEP] Verifying new install...
python -c "from app.core.ffmpeg_detector import detect_status; s=detect_status(); print('Installed:', s.installed); print('Version :', s.version); print('Path    :', s.path)"

if exist ffmpeg_backup (
    echo  [STEP] Removing backup after successful update.
    rmdir /S /Q ffmpeg_backup
)

echo.
echo  [ OK ] FFmpeg updated successfully.
pause
exit /b 0
