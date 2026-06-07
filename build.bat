@echo off
REM Video Player Pro - Nuitka Build Script
REM Run: pip install nuitka  (first time only)

echo [1/6] Cleaning old build...
if exist "dist" rmdir /s /q "dist"
if exist "main.build" rmdir /s /q "main.build"
if exist "main.dist" rmdir /s /q "main.dist"

echo [2/6] Building with Nuitka (standalone)...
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

echo [3/6] Cleaning build artifacts...
if exist "dist\main.build" rmdir /s /q "dist\main.build"

echo [4/6] Creating runtime folders...
if not exist "dist\main.dist\data" mkdir "dist\main.dist\data"
if not exist "dist\main.dist\screenshots" mkdir "dist\main.dist\screenshots"

echo [5/6] Copying plugin __init__.py files...
robocopy "plugins_available" "dist\main.dist\plugins_available" "__init__.py" /s >nul
if errorlevel 8 (
    echo [WARNING] robocopy encountered errors copying plugin files.
)

echo [6/6] Done.
echo.
echo Output folder: dist\main.dist\
echo.
echo To distribute: rename dist\main.dist\ to VideoPlayerPro and zip it.
echo Users run VideoPlayerPro\main.exe
echo.
pause
