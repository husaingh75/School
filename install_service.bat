@echo off
rem  Installs (or reinstalls) the school app as a Windows service.
rem  Put this file in the project folder (next to manage.py), then right-click > Run as administrator.
rem  Run it again after every update or change of files.
setlocal
chcp 65001 >nul
set "SERVICE=SchoolApp"
set "PORT=8000"
cd /d "%~dp0"
set "APP=%~dp0"
set "APP=%APP:~0,-1%"
set "PY=.venv\Scripts\python.exe"

net session >nul 2>&1
if errorlevel 1 goto noadmin
if not exist manage.py goto wrongfolder

rem --- NSSM: copy it to System32 if it is next to this file ---
if exist "%SystemRoot%\System32\nssm.exe" goto have_nssm
if exist nssm.exe copy /y nssm.exe "%SystemRoot%\System32\nssm.exe" >nul
where nssm >nul 2>&1
if errorlevel 1 goto nonssm
:have_nssm

echo Stopping the old service, if there is one...
nssm stop %SERVICE% >nul 2>&1
nssm remove %SERVICE% confirm >nul 2>&1

echo Preparing Python...
"%PY%" -c "" >nul 2>&1
if not errorlevel 1 goto have_venv
py -m venv --clear .venv
if errorlevel 1 goto failed
:have_venv
rem --- use the wheels folder (no internet needed) when it is there ---
set "SOURCE="
if exist wheels set "SOURCE=--no-index --find-links=wheels"
"%PY%" -m pip install -q %SOURCE% -r requirements.txt waitress tzdata
if errorlevel 1 goto failed

if not exist data mkdir data
if not exist logs mkdir logs
if not exist data\secret_key.txt "%PY%" -c "import secrets;print(secrets.token_hex(32))" > data\secret_key.txt
set /p KEY=<data\secret_key.txt
set "NEWDB="
if not exist data\school.sqlite3 set "NEWDB=1"

echo Updating the database and files...
set "DEBUG=0"
set "SECRET_KEY=%KEY%"
"%PY%" manage.py migrate
if errorlevel 1 goto failed
if defined NEWDB "%PY%" manage.py seed
"%PY%" manage.py collectstatic --noinput
if errorlevel 1 goto failed

echo Creating the service...
nssm install %SERVICE% "%APP%\.venv\Scripts\python.exe"
if errorlevel 1 goto failed
nssm set %SERVICE% AppParameters "-m waitress --listen=0.0.0.0:%PORT% --threads=8 config.wsgi:application"
nssm set %SERVICE% AppDirectory "%APP%"
nssm set %SERVICE% AppEnvironmentExtra DEBUG=0 SECRET_KEY=%KEY%
nssm set %SERVICE% Start SERVICE_AUTO_START
nssm set %SERVICE% AppStdout "%APP%\logs\service.log"
nssm set %SERVICE% AppStderr "%APP%\logs\service.log"
nssm set %SERVICE% AppRotateFiles 1
nssm set %SERVICE% AppRotateBytes 5000000

rem --- allow other computers on the same private/office network ---
netsh advfirewall firewall delete rule name="%SERVICE%" >nul 2>&1
netsh advfirewall firewall add rule name="%SERVICE%" dir=in action=allow protocol=TCP localport=%PORT% profile=private,domain >nul

nssm start %SERVICE%
timeout /t 5 >nul
nssm status %SERVICE%
echo.
echo Open http://127.0.0.1:%PORT%
echo If it does not open, read logs\service.log
pause
exit /b 0

:noadmin
echo Right-click this file and choose "Run as administrator".
pause
exit /b 1
:wrongfolder
echo Put this file in the project folder, next to manage.py.
pause
exit /b 1
:nonssm
echo nssm.exe was not found. Put nssm.exe (from the win64 folder) next to this file and run again.
pause
exit /b 1
:failed
echo.
echo Something went wrong. Take a screenshot of this window and send it.
pause
exit /b 1
