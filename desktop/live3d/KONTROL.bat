@echo off
setlocal
cd /d "%~dp0..\.."
if not exist ".venv\Scripts\python.exe" (
 echo Once kurulum.bat calistirin.
 exit /b 1
)
".venv\Scripts\python.exe" -X utf8 -m desktop.live3d.backend.verify_install
set "RESULT=%errorlevel%"
pause
exit /b %RESULT%
