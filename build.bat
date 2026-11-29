@echo off
REM Video Player Pro - Nuitka Build Script
REM
REM Usage:
REM   build.bat          incremental update of dist\main.dist (user data preserved)
REM   build.bat clean    full reinstall of program files (user data still preserved)
REM
REM How it works:
REM   1. Nuitka only writes to build_out\main.dist (a staging folder) - dist is NEVER deleted
REM   2. tools\deploy_build.py mirrors staging into dist\main.dist and skips user data:
REM      data\, screenshots\, build_backup\, config.toml, *.log, *.bak
REM   3. user data is backed up to build_backup\<timestamp>\ before every deploy,
REM      verified afterwards, and restored automatically if anything fails
setlocal
cd /d "%~dp0"
chcp 65001 >nul

set "CLEAN_FLAG="
if /I "%~1"=="clean" set "CLEAN_FLAG=--clean"
if /I "%~1"=="--clean" set "CLEAN_FLAG=--clean"

echo [1/6] Preparing staging folder (dist is NOT touched)...
if not exist "libs\mpv\libmpv-2.dll" goto :missing_libmpv
if not exist "build_out" mkdir "build_out"
if exist "build_out\main.dist" rmdir /s /q "build_out\main.dist"

echo [2/6] Building with Nuitka (standalone)...
set "ICON_FLAG="
if exist "resources\app.ico" set "ICON_FLAG=--windows-icon-from-ico=resources\app.ico"

python -m nuitka ^
    --standalone ^
    --disable-console ^
    --enable-plugin=pyqt6 ^
    %ICON_FLAG% ^
    --include-package=plugins_available ^
    --include-package-data=plugins_available ^
    --include-module=core.player.mpv_player ^
    --include-module=core.player.playback_state ^
    --include-data-file=config.toml=config.toml ^
    --include-data-file=libs\mpv\libmpv-2.dll=libmpv-2.dll ^
    --output-dir=build_out ^
    main.py
if errorlevel 1 goto :build_failed

echo [3/6] Copying plugin __init__.py files into staging...
robocopy "plugins_available" "build_out\main.dist\plugins_available" "__init__.py" /s /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 echo [WARNING] robocopy had errors while copying plugin files.

echo [4/6] Smoke test: can the built exe start?
pushd "build_out\main.dist"
start /wait "" "main.exe" --selftest
set "SMOKE_EXIT=%ERRORLEVEL%"
popd
if not "%SMOKE_EXIT%"=="0" goto :smoke_failed
echo   ok - all modules import

echo [5/6] Deploying to dist\main.dist (user data preserved)...
python tools\deploy_build.py %CLEAN_FLAG%
if errorlevel 1 goto :deploy_failed

echo [6/6] Done.
echo.
echo Output folder : dist\main.dist\
echo User data     : data\ screenshots\ config.toml *.log  (never overwritten)
echo Rollback copy : build_backup\  (keeps the latest 3)
echo.
echo Tip: delete build_out\ to force a completely fresh Nuitka build.
echo.
pause
exit /b 0

:build_failed
echo.
echo [FAIL] Nuitka build failed.
echo        dist\main.dist was NOT touched - existing data and settings are safe.
echo.
pause
exit /b 1

:smoke_failed
echo.
echo [FAIL] The built exe cannot start (selftest import failed).
echo        dist\main.dist was NOT touched - your install and data are safe.
echo        Fix: a module is imported dynamically / lazily but Nuitka cannot see it.
echo        Add it to the --include-module list in build.bat and in main.py SELFTEST_MODULES.
echo.
pause
exit /b 1

:missing_libmpv
echo.
echo [FAIL] libs\mpv\libmpv-2.dll not found.
echo        The repo does not ship this 100MB+ runtime; download a 64-bit build:
echo        https://sourceforge.net/projects/mpv-player-windows/files/libmpv/
echo        Put it at libs\mpv\libmpv-2.dll and run build.bat again.
echo.
pause
exit /b 1

:deploy_failed
echo.
echo [FAIL] Deploy failed.
echo        User data was restored from build_backup\ (see the log above).
echo        Your previous install is still usable.
echo.
pause
exit /b 1
