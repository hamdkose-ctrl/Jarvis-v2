@echo off
setlocal
cd /d "%~dp0"
echo Jarvis ve maskot kapali olmali.
call KUR.bat --deps-only
if errorlevel 1 goto fail
where py >nul 2>&1
if errorlevel 1 goto python
py -3 backend\install.py %*
if errorlevel 1 goto fail
goto install
:python
python backend\install.py %*
if errorlevel 1 goto fail
:install
call KUR.bat
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo Kurulum tamamlanamadi. Hatayi kontrol edin; JARVIS acmadan BAGLA.bat yeniden calistirilabilir.
pause
exit /b 1
