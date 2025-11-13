@echo off
echo ========================================
echo Installing Excel Cleaning Tool Dependencies
echo ========================================
echo.

echo [1/2] Installing Backend Dependencies (Python)...
cd backend
python -m pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo ERROR: Failed to install backend dependencies
    pause
    exit /b 1
)
echo Backend dependencies installed successfully!
echo.

cd ..
echo [2/2] Installing Frontend Dependencies (Node.js)...
cd frontend
call npm install
if %errorlevel% neq 0 (
    echo ERROR: Failed to install frontend dependencies
    pause
    exit /b 1
)
echo Frontend dependencies installed successfully!
echo.

cd ..
echo ========================================
echo All dependencies installed successfully!
echo ========================================
echo.
echo Next steps:
echo Run start_project.bat to start both servers in one command!
echo (Or use start_backend.bat and start_frontend.bat separately)
echo.
pause

