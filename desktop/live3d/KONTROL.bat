@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 goto python
py -3 backend\verify_install.py %*
set "RESULT=%errorlevel%"
goto done
:python
python backend\verify_install.py %*
set "RESULT=%errorlevel%"
:done
pause
exit /b %RESULT%
