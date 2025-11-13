@echo off
echo ========================================
echo Fixing Frontend Dependencies
echo ========================================
echo.

cd /d "%~dp0frontend"

echo Step 1: Cleaning old dependencies...
if exist node_modules (
    echo Removing node_modules...
    rmdir /s /q node_modules
)
if exist package-lock.json (
    echo Removing package-lock.json...
    del /q package-lock.json
)
echo Done.
echo.

echo Step 2: Installing fresh dependencies...
echo This may take a few minutes...
echo.
call npm install --legacy-peer-deps
if errorlevel 1 (
    echo.
    echo Trying standard npm install...
    call npm install
    if errorlevel 1 (
        echo.
        echo ERROR: Installation failed. Please check your Node.js installation.
        echo Make sure you have Node.js 14+ installed.
        pause
        exit /b 1
    )
)

echo.
echo Step 3: Verifying installation...
if exist "node_modules\.bin\react-scripts.cmd" (
    echo ✓ react-scripts installed successfully
) else (
    echo ✗ react-scripts not found - installation may have failed
    pause
    exit /b 1
)

echo.
echo ========================================
echo Frontend dependencies fixed successfully!
echo ========================================
echo.
echo You can now run: start_project.bat
echo.
pause

