@echo off
REM Video Player Pro - Nuitka Build Script
REM Run: pip install nuitka  (first time only)

echo [1/4] Cleaning old build...
if exist "dist" rmdir /s /q "dist"
if exist "main.build" rmdir /s /q "main.build"
if exist "main.dist" rmdir /s /q "main.dist"

echo [2/4] Building with Nuitka (standalone)...
python -m nuitka ^
    --standalone ^
    --disable-console ^
    --enable-plugin=pyqt6 ^
    --include-data-dir=plugins_available=plugins_available ^
    --include-data-dir=plugins=plugins ^
    --include-data-file=config.toml=config.toml ^
    --include-data-file=libs\mpv\libmpv-2.dll=libmpv-2.dll ^
    --output-dir=dist ^
    main.py

if errorlevel 1 (
    echo [FAIL] Build failed.
    pause
    exit /b 1
)

echo [3/4] Creating runtime folders...
if not exist "dist\main.dist\data" mkdir "dist\main.dist\data"
if not exist "dist\main.dist\screenshots" mkdir "dist\main.dist\screenshots"

echo [4/4] Done.
echo Output: dist\main.dist\main.exe
pause
