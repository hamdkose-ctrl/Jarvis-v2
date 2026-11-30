@echo off
setlocal
cd /d "%~dp0"
where node >nul 2>&1
if errorlevel 1 (
 echo Node.js LTS kurulu degil. https://nodejs.org/ adresinden LTS surumunu kurup tekrar acin.
 pause
 exit /b 1
)
where npm >nul 2>&1
if errorlevel 1 (
 echo npm bulunamadi. Node.js LTS kurulumunu kontrol edin.
 pause
 exit /b 1
)
if not exist "node_modules\electron\dist\electron.exe" goto setup
if not exist "node_modules\three\build\three.module.js" goto setup
goto run
:setup
echo Ilk kurulum: Electron ve Three.js indirilecek. Internet gerekiyor.
choice /C EH /N /M "Devam edilsin mi? [E/H] "
if errorlevel 2 exit /b 0
call npm install --no-audit --no-fund
if errorlevel 1 (
 echo Kurulum basarisiz. Yukaridaki hata mesajini kontrol edin.
 pause
 exit /b 1
)
:run
echo SADECE GORSEL ONIZLEME - Gercek motor bagli degildir.
echo Gercek kullanim icin JARVIS normal baslaticisini acin.
call npm start
if errorlevel 1 pause
