@echo off
REM Video Player Pro - Nuitka Build Script
REM Run: pip install nuitka  (first time only)
setlocal

REM Runtime data backup dir (project root, survives rmdir dist)
set "DATA_BACKUP=build_data_backup"

echo [1/7] Backing up runtime data...
if exist "dist\main.dist\data" (
    robocopy "dist\main.dist\data" "%DATA_BACKUP%\data" /E /NFL /NDL /NJH /NJS >nul
    if errorlevel 8 goto :fail
    echo   data backed up to %DATA_BACKUP%\data
) else (
    echo   (no existing data to back up)
)
if exist "dist\main.dist\screenshots" (
    robocopy "dist\main.dist\screenshots" "%DATA_BACKUP%\screenshots" /E /NFL /NDL /NJH /NJS >nul
    if errorlevel 8 goto :fail
    echo   screenshots backed up
)

echo [2/7] Cleaning old build...
if exist "dist" rmdir /s /q "dist"
if exist "main.build" rmdir /s /q "main.build"
if exist "main.dist" rmdir /s /q "main.dist"

echo [3/7] Building with Nuitka (standalone)...
set ICON_FLAG=
if exist "resources\app.ico" set ICON_FLAG=--windows-icon-from-ico=resources\app.ico

python -m nuitka ^
    --standalone ^
    --disable-console ^
    --enable-plugin=pyqt6 ^
    %ICON_FLAG% ^
    --include-package=plugins_available ^
    --include-package-data=plugins_available ^
    --include-data-file=config.toml=config.toml ^
    --include-data-file=libs\mpv\libmpv-2.dll=libmpv-2.dll ^
    --output-dir=dist ^
    main.py

if errorlevel 1 (
    echo [FAIL] Build failed.
    pause
    exit /b 1
)

echo [4/7] Cleaning build artifacts...
if exist "dist\main.build" rmdir /s /q "dist\main.build"

echo [5/7] Creating runtime folders...
if not exist "dist\main.dist\data" mkdir "dist\main.dist\data"
if not exist "dist\main.dist\screenshots" mkdir "dist\main.dist\screenshots"

echo [6/7] Restoring runtime data from backup...
if exist "%DATA_BACKUP%\data" (
    robocopy "%DATA_BACKUP%\data" "dist\main.dist\data" /E /NFL /NDL /NJH /NJS >nul
    if errorlevel 8 goto :fail
    echo   data restored
)
if exist "%DATA_BACKUP%\screenshots" (
    robocopy "%DATA_BACKUP%\screenshots" "dist\main.dist\screenshots" /E /NFL /NDL /NJH /NJS >nul
    if errorlevel 8 goto :fail
    echo   screenshots restored
)

echo [7/7] Copying plugin __init__.py files...
robocopy "plugins_available" "dist\main.dist\plugins_available" "__init__.py" /s >nul
if errorlevel 8 (
    echo [WARNING] robocopy encountered errors copying plugin files.
)

echo.
echo Output folder: dist\main.dist\
echo Runtime data preserved in: %DATA_BACKUP%\  (safety copy, can be deleted)
echo.
pause
exit /b 0

:fail
echo [FAIL] Backup/restore failed.
pause
exit /b 1
