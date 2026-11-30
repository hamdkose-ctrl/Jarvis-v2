@echo off
setlocal
cd /d "%~dp0"
where npm >nul 2>&1
if errorlevel 1 (echo Node.js LTS gerekli. & exit /b 1)
where node >nul 2>&1
if errorlevel 1 (echo Node.js LTS gerekli. & exit /b 1)
call :ui --check-package
if errorlevel 1 exit /b 1
set "TARGET=%LOCALAPPDATA%\Jarvis\live3d"
if not exist "%TARGET%" (
 mkdir "%TARGET%"
 if errorlevel 1 exit /b 1
)
call :deps_check
if not errorlevel 1 goto deps_done
if errorlevel 2 exit /b 1
if /I "%CD%"=="%TARGET%" goto npm_install
copy /y "%CD%\package.json" "%TARGET%\package.json" >nul
if errorlevel 1 (echo package.json kopyalanamadi. & exit /b 1)
:npm_install
set "ELECTRON_SKIP_BINARY_DOWNLOAD="
call npm --prefix "%TARGET%" install --no-audit --no-fund --ignore-scripts=false
if errorlevel 1 (echo Bagimlilik kurulumu basarisiz. & exit /b 1)
call :deps_check
if not errorlevel 1 goto deps_done
if errorlevel 2 exit /b 1
call :deps_check --repair
if errorlevel 1 exit /b 1
call npm --prefix "%TARGET%" install --no-audit --no-fund --ignore-scripts=false
if errorlevel 1 (echo Bagimlilik onarimi basarisiz. & exit /b 1)
call :deps_check
if errorlevel 1 (echo Bagimlilik onarimindan sonra yukaridaki eksik dosyalar hala bulunamadi. & exit /b 1)

:deps_done
if /I "%~1"=="--deps-only" exit /b 0
call :ui
if errorlevel 1 exit /b 1
cd /d "%TARGET%"
if exist "jarvis-state.cjs" del /q "jarvis-state.cjs"
if exist "test-state.cjs" del /q "test-state.cjs"
rem Yalniz bilinen eski paket dokumanlari; kullanici verileri ve klasorleri korunur.
for %%F in (V38_OKU.txt V39_OKU.txt V40_OKU.txt V41_OKU.txt V42_OKU.txt V43_OKU.txt V44_OKU.txt V45_OKU.txt V46_OKU.txt V47_OKU.txt V48_OKU.txt V49_OKU.txt V50_OKU.txt V50_1_OKU.txt V51_OKU.txt V52_OKU.txt) do if exist "%%F" del /q "%%F"
echo Kurulum tamam. JARVIS'i normal baslaticisindan acin.
exit /b 0

:ui
where py >nul 2>&1
if errorlevel 1 goto ui_python
py -3 backend\deploy_ui.py %*
exit /b %errorlevel%
:ui_python
python backend\deploy_ui.py %*
exit /b %errorlevel%

:deps_check
where py >nul 2>&1
if errorlevel 1 goto deps_python
py -3 backend\check_deps.py %*
exit /b %errorlevel%
:deps_python
python backend\check_deps.py %*
exit /b %errorlevel%
