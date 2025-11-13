@echo off
setlocal enabledelayedexpansion

REM Change to script directory
cd /d "%~dp0"

echo ========================================
echo Excel Cleaning Tool - Starting...
echo ========================================
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH
    pause
    exit /b 1
)

REM Check Node.js
node --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Node.js is not installed or not in PATH
    pause
    exit /b 1
)

REM Check and install backend dependencies
echo [1/3] Checking Backend Dependencies...
cd backend
python -c "import uvicorn, pandas, openpyxl" 2>nul
if errorlevel 1 (
    echo Installing backend dependencies (this may take a few minutes)...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo ERROR: Failed to install backend dependencies
        cd ..
        pause
        exit /b 1
    )
    echo Backend dependencies installed successfully
) else (
    echo Backend dependencies OK
)
cd ..

REM Check and install frontend dependencies - SIMPLIFIED TO AVOID SYNTAX ERRORS
echo.
echo [2/3] Checking Frontend Dependencies...
cd frontend

REM Check if node_modules exists
if not exist "node_modules" goto :install_frontend_deps

REM Check if react-scripts exists
if not exist "node_modules\.bin\react-scripts.cmd" goto :install_react_scripts_only

echo Frontend dependencies OK
goto :frontend_deps_ok

:install_frontend_deps
echo Installing frontend dependencies (this may take a few minutes)...
call npm install --legacy-peer-deps
if errorlevel 1 (
    echo ERROR: Failed to install frontend dependencies
    echo Please run fix_frontend.bat to fix dependencies
    cd ..
    pause
    exit /b 1
)
echo Frontend dependencies installed successfully
goto :frontend_deps_ok

:install_react_scripts_only
echo react-scripts missing, installing...
call npm install react-scripts --save --legacy-peer-deps
if errorlevel 1 (
    echo ERROR: react-scripts installation failed
    echo Please run fix_frontend.bat to fix dependencies
    cd ..
    pause
    exit /b 1
)
if not exist "node_modules\.bin\react-scripts.cmd" (
    echo ERROR: react-scripts still not found
    echo Please run fix_frontend.bat to fix dependencies
    cd ..
    pause
    exit /b 1
)
echo Frontend dependencies OK

:frontend_deps_ok
cd ..

REM Start backend in background
echo.
echo [3/3] Starting Servers...
echo.
echo Starting Backend (FastAPI) on port 5000...
cd backend
start /min cmd /c "python -m uvicorn app:app --reload --host 0.0.0.0 --port 5000"
cd ..

REM Wait for backend to start
echo Waiting for backend to start...
timeout /t 4 /nobreak >nul

REM Check if backend started successfully
set backend_ready=0
for /l %%i in (1,1,5) do (
    netstat -ano | findstr ":5000" | findstr "LISTENING" >nul
    if not errorlevel 1 (
        set backend_ready=1
        goto :check_backend
    )
    timeout /t 1 /nobreak >nul
)
:check_backend
if !backend_ready!==1 (
    echo ✓ Backend server is running on port 5000
) else (
    echo WARNING: Backend may not have started. Continuing anyway...
)

REM Start frontend (this will run in foreground and block)
echo.
echo Starting Frontend (React) on port 3000...
echo.
echo ========================================
echo Application URL: http://localhost:3000
echo ========================================
echo.
echo IMPORTANT: Keep this window open!
echo Press Ctrl+C to stop both servers
echo.
cd frontend

REM Use npx to ensure we use the local react-scripts
if exist "node_modules\.bin\react-scripts.cmd" (
    call npm start
) else (
    echo ERROR: react-scripts not found. Please run fix_frontend.bat
    cd ..
    pause
    exit /b 1
)

REM Cleanup: Kill backend when frontend stops
echo.
echo Stopping backend server...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":5000" ^| findstr "LISTENING"') do (
    taskkill /F /PID %%a >nul 2>&1
)
cd ..

echo.
echo Both servers stopped.
pause
