@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Updating the database (safe to run every time)...
py manage.py migrate
if errorlevel 1 (
  echo.
  echo Something went wrong. Take a screenshot of this window and send it.
  pause
  exit /b 1
)
echo.
echo Open http://127.0.0.1:8000 in your browser. Close this window to stop the system.
py manage.py runserver 127.0.0.1:8000
pause
