@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ========================================
echo Excel Cleaning AI - Starting Project
echo ========================================
echo.

REM Start Backend
echo [1/2] Starting Backend Server...
cd backend
start "Backend Server - Port 5000" cmd /k "cd /d %~dp0backend && python -m uvicorn app:app --reload --host 0.0.0.0 --port 5000"
cd ..

REM Wait for backend to start
timeout /t 3 /nobreak >nul

REM Start Frontend
echo [2/2] Starting Frontend Server...
cd frontend

REM Check if dependencies are installed
if exist "node_modules\.bin\react-scripts.cmd" (
    echo Frontend dependencies found. Starting server...
    start "Frontend Server - Port 3000" cmd /k "cd /d %~dp0frontend && npm start"
) else (
    echo Frontend dependencies not found. Installing...
    echo This may take a few minutes...
    call npm install --legacy-peer-deps
    if exist "node_modules\.bin\react-scripts.cmd" (
        echo Dependencies installed! Starting server...
        start "Frontend Server - Port 3000" cmd /k "cd /d %~dp0frontend && npm start"
    ) else (
        echo Using npx fallback...
        start "Frontend Server - Port 3000" cmd /k "cd /d %~dp0frontend && npx --yes react-scripts start"
    )
)
cd ..

echo.
echo ========================================
echo Project Started!
echo ========================================
echo Backend:  http://localhost:5000
echo Frontend: http://localhost:3000
echo ========================================
echo.
echo Wait 30-60 seconds for frontend to compile.
echo Check the server windows for status.
echo.
timeout /t 2 /nobreak >nul
