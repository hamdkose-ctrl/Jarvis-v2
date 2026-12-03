@echo off
setlocal EnableExtensions
set "APP_ROOT=%~dp0.."
chcp 65001 >nul
cd /d "%APP_ROOT%\"

title JARVIS Kurulum
set "LOG=%APP_ROOT%\kurulum.log"
set "NEWVENV=%APP_ROOT%\.venv_install"
set "VENV=%APP_ROOT%\.venv"
set "OLDVENV=%APP_ROOT%\.venv_backup"
if /I "%~1"=="--video-only" goto video_only
if /I "%~1"=="--hooks-only" goto hooks_only
if /I "%~1"=="--desktop-only" goto desktop_only

>"%LOG%" echo ===== JARVIS KURULUM LOGU =====
>>"%LOG%" echo Tarih: %date% %time%
>>"%LOG%" echo Klasor: %cd%

echo.
echo ========================================
echo          JARVIS KURULUM
echo ========================================
echo.

echo Jarvis aciksa once kapat. Ayarlarin ve anahtarlarin korunacak.
echo Internetten paket ve model indirilecek; ilk kurulum uzun surebilir.
echo [1/9] Python kontrol ediliyor...
set "PY_CMD="
for %%V in (3.13 3.14 3.12 3.11 3.10) do (
if not defined PY_CMD (
py -%%V -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY_CMD=py -%%V"
)
)
if not defined PY_CMD (
where python >nul 2>nul
if not errorlevel 1 (
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
if not errorlevel 1 set "PY_CMD=python"
)
)
if not defined PY_CMD goto python_yok

%PY_CMD% -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >>"%LOG%" 2>&1
if errorlevel 1 goto python_eski
for /f "delims=" %%V in ('%PY_CMD% -c "import sys; print(sys.version.split()[0])"') do set "PYVER=%%V"
%PY_CMD% -c "import sys; raise SystemExit(0 if sys.version_info >= (3,15) else 1)" >nul 2>nul
if not errorlevel 1 (
echo UYARI: Python %PYVER% deneysel; bazi istege bagli paketler atlanabilir.
>>"%LOG%" echo UYARI: Python %PYVER% deneysel; istege bagli paketler atlanabilir.
)
echo OK - Python %PYVER%
>>"%LOG%" echo Python: %PYVER%

echo [2/9] Temiz sanal ortam hazirlaniyor...
if exist "%NEWVENV%" rmdir /s /q "%NEWVENV%" >>"%LOG%" 2>&1
%PY_CMD% -m venv "%NEWVENV%" >>"%LOG%" 2>&1
if errorlevel 1 goto hata_venv
if not exist "%NEWVENV%\Scripts\python.exe" goto hata_venv
echo       OK

echo [3/9] pip hazirlaniyor...
"%NEWVENV%\Scripts\python.exe" -m pip install --upgrade pip >>"%LOG%" 2>&1
if errorlevel 1 goto hata_pip
echo       OK

echo [4/9] JARVIS, yerel ses, belge ve tarayici paketleri kuruluyor...
if not exist "%APP_ROOT%\requirements.lock.txt" goto hata_paket
if not exist "%APP_ROOT%\requirements-bundle.txt" goto hata_paket
"%NEWVENV%\Scripts\python.exe" -m pip install -r "%APP_ROOT%\requirements.lock.txt" -r "%APP_ROOT%\requirements-bundle.txt" >>"%LOG%" 2>&1
if errorlevel 1 (
echo UYARI: Tam paket cozumlemesi basarisiz; eksikler atlanarak devam ediliyor.
>>"%LOG%" echo UYARI: Tam paket cozumlemesi basarisiz; paketler tek tek denenecek.
"%NEWVENV%\Scripts\python.exe" -X utf8 "%APP_ROOT%\scripts\kurulum_paketleri.py" >>"%LOG%" 2>&1
if errorlevel 1 >>"%LOG%" echo UYARI: Bazi paketler kurulamadi; cekirdek dogrulamasi belirleyecek.
echo UYARI: Tam cozumleme basarisiz; kullanilabilir paketler tek tek denendi.
) else (
echo OK
)
"%NEWVENV%\Scripts\python.exe" -m pip check >>"%LOG%" 2>&1
if errorlevel 1 (
echo UYARI: Paket bagimliliklari tam degil; Jarvis cekirdegi yine calisir.
>>"%LOG%" echo UYARI: pip check eksik bagimlilik bildirdi.
) else (
echo OK
)

echo [5/9] Tarayici ajani icin Chromium hazirlaniyor...
"%NEWVENV%\Scripts\python.exe" -m playwright install chromium >>"%LOG%" 2>&1
if errorlevel 1 (
echo UYARI: Chromium kurulamadi; tarayici ajani olmadan devam ediliyor.
>>"%LOG%" echo UYARI: Chromium kurulumu basarisiz; istege bagli adim atlandi.
) else (
echo OK
)

echo [6/9] Video araclari (FFmpeg/FFprobe) hazirlaniyor...
call :video_tools

echo [7/9] Hey Jarvis ve yerel Turkce ses modelleri hazirlaniyor...
echo Ilk indirme uzun surebilir. Internet ve bos disk alani gerektirir.
"%NEWVENV%\Scripts\python.exe" -X utf8 "%APP_ROOT%\scripts\kurulum_ekleri.py" models >>"%LOG%" 2>&1
if errorlevel 1 (
echo UYARI: Bazi ses/uyandirma modelleri eksik; Jarvis yine acilir.
echo Ayrinti kurulum.log dosyasinda; modeli sonra Ayarlar'dan indirebilirsin.
>>"%LOG%" echo UYARI: Model hazirligi tamamlanamadi; istege bagli adim atlandi.
) else (
echo OK
)

echo [8/9] Kurulum dogrulaniyor...
"%NEWVENV%\Scripts\python.exe" -c "import psutil; from google import genai; import speech_recognition, sounddevice, requests; print('core imports OK')" >>"%LOG%" 2>&1
if errorlevel 1 goto hata_dogrulama
echo OK - Cekirdek importlari hazir.

echo Masaustu maskot bagimliliklari ve arayuzu hazirlaniyor...
"%NEWVENV%\Scripts\python.exe" -X utf8 -m desktop.live3d.backend.deploy_ui --install >>"%LOG%" 2>&1
if errorlevel 1 goto hata_masaustu

echo [9/9] Dogrulanan ortam devreye aliniyor...
rem Yeni ortam tamamen dogrulanmadan mevcut calisan .venv'e dokunulmaz.
if exist "%OLDVENV%" if not exist "%VENV%" (
    move "%OLDVENV%" "%VENV%" >>"%LOG%" 2>&1
    if errorlevel 1 goto hata_degistir
)
if exist "%OLDVENV%" rmdir /s /q "%OLDVENV%" >>"%LOG%" 2>&1
if exist "%OLDVENV%" goto hata_degistir
if exist "%VENV%" (
    move "%VENV%" "%OLDVENV%" >>"%LOG%" 2>&1
    if errorlevel 1 goto hata_degistir
)
move "%NEWVENV%" "%VENV%" >>"%LOG%" 2>&1
if errorlevel 1 goto hata_degistir
"%VENV%\Scripts\python.exe" -X utf8 "%APP_ROOT%\scripts\kurulum_ekleri.py" report >>"%LOG%" 2>&1
if errorlevel 1 (
echo UYARI: Kurulum raporu yazilamadi; Jarvis yine acilabilir.
>>"%LOG%" echo UYARI: Kurulum raporu yazilamadi.
) else (
echo OK - Kurulum raporu hazir.
)
rem Onceki ortam .venv_backup altinda geri donus icin korunur.
"%VENV%\Scripts\python.exe" -X utf8 "%APP_ROOT%\scripts\kurulum_temizligi.py" >>"%LOG%" 2>&1
if errorlevel 1 echo UYARI: Temizlik tamamlanamadi. kurulum.log dosyasina bak.

if exist "%APP_ROOT%\.git" (
call :install_hooks
if errorlevel 1 (
echo UYARI: Git kancalari kurulamadi. Kurulum tamamlandi.
>>"%LOG%" echo UYARI: Git kancalari kurulamadi.
)
)

echo       OK
echo.
echo ========================================
echo      JARVIS KURULUMU TAMAMLANDI
echo ========================================
echo.
echo Kurulum kaydi: kurulum.log
>>"%LOG%" echo KURULUM BASARILI
echo.
choice /C EH /N /T 10 /D E /M "Jarvis simdi baslatilsin mi? E=Evet H=Hayir (10 sn): "
if errorlevel 2 goto kurulum_tamam
echo Jarvis baslatiliyor...
start "" "%APP_ROOT%\baslat.bat"
:kurulum_tamam
echo.
pause
exit /b 0

:install_hooks
echo Git kancalari hazirlaniyor...
if exist "%VENV%\Scripts\python.exe" (
"%VENV%\Scripts\python.exe" -X utf8 "%APP_ROOT%\scripts\install_git_hooks.py" >>"%LOG%" 2>&1
) else (
py -3 -X utf8 "%APP_ROOT%\scripts\install_git_hooks.py" >>"%LOG%" 2>&1
)
if errorlevel 1 exit /b 1
echo OK
exit /b 0

:video_tools
where ffmpeg >nul 2>nul
if errorlevel 1 goto video_tools_eksik
where ffprobe >nul 2>nul
if errorlevel 1 goto video_tools_eksik
echo OK - FFmpeg ve FFprobe zaten kurulu.
>>"%LOG%" echo FFmpeg: zaten kurulu.
exit /b 0

:video_tools_eksik
where winget >nul 2>nul
if errorlevel 1 (
echo UYARI: FFmpeg/FFprobe yok ve WinGet bulunamadi. Video araclari atlandi.
>>"%LOG%" echo UYARI: FFmpeg/FFprobe yok; WinGet bulunamadi.
exit /b 0
)
choice /C EH /N /M "FFmpeg ve FFprobe kurulsun mu? E=Evet H=Hayir: "
if errorlevel 2 (
echo UYARI: Video araclari atlandi. FFmpeg/FFprobe olmadan video islemleri calismaz.
>>"%LOG%" echo UYARI: Video araclari kullanici tarafindan atlandi.
exit /b 0
)
echo WinGet ile FFmpeg kuruluyor... Ilk indirme uzun surebilir.
winget install --id Gyan.FFmpeg --exact --source winget --scope user >>"%LOG%" 2>&1
if errorlevel 1 (
echo UYARI: FFmpeg kurulumu tamamlanamadi. Ayrinti kurulum.log dosyasinda.
>>"%LOG%" echo UYARI: FFmpeg kurulumu basarisiz.
exit /b 0
)
where ffmpeg >nul 2>nul
if errorlevel 1 goto video_tools_yol
where ffprobe >nul 2>nul
if errorlevel 1 goto video_tools_yol
echo OK - FFmpeg ve FFprobe kuruldu.
>>"%LOG%" echo FFmpeg: kuruldu.
exit /b 0

:video_tools_yol
echo UYARI: FFmpeg kuruldu ancak FFmpeg/FFprobe PATH'te gorunmuyor.
echo Jarvis'i kapatip yeniden acin; PATH yenilenince video araclari hazir olur.
>>"%LOG%" echo UYARI: FFmpeg kuruldu; PATH yenilenmesi bekleniyor.
exit /b 0

:video_only
echo.
echo ========================================
echo JARVIS VIDEO ARACLARI KURULUMU
echo ========================================
echo.
call :video_tools
echo.
pause
exit /b 0

:hooks_only
echo.
echo ========================================
echo JARVIS GIT KANCALARI KURULUMU
echo ========================================
echo.
if not exist "%APP_ROOT%\.git" goto hooks_yok
call :install_hooks
if errorlevel 1 goto hooks_hata
echo.
pause
exit /b 0

:hooks_yok
echo HATA: Bu klasor Git deposu degil; Git kancalari kurulmadi.
pause
exit /b 1

:hooks_hata
echo HATA: Git kancalari kurulamadi. Ayrinti kurulum.log dosyasinda.
pause
exit /b 1

:desktop_only
if exist "%VENV%\Scripts\python.exe" (
    "%VENV%\Scripts\python.exe" -X utf8 -m desktop.live3d.backend.deploy_ui --install
    if errorlevel 1 exit /b 1
    exit /b 0
)
echo Mevcut Python ortami bulunamadi. Normal kurulum.bat calistirin.
exit /b 1

:hata_masaustu
echo HATA: Masaustu arayuzu kurulamadi. Ayrinti kurulum.log dosyasinda.
call :log_tail
goto hata_son

:python_yok
echo.
echo HATA: Python bulunamadi.
echo Python 3.13 veya 3.14 kur (3.10-3.15 desteklenir).
echo 3.15 deneyseldir; bazi istege bagli paketler atlanabilir.
echo Kurulumda "Add python.exe to PATH" secenegini isaretle.
call :log_tail
goto hata_son

:python_eski
echo.
echo HATA: Python 3.10 veya daha yeni bir surum gerekli.
call :log_tail
goto hata_son

:hata_venv
echo.
echo HATA: Temiz sanal ortam olusturulamadi.
call :log_tail
goto hata_son

:hata_pip
echo.
echo HATA: pip hazirlanamadi.
call :log_tail
goto hata_son

:hata_paket
echo.
echo HATA: Temel JARVIS paketleri kurulamadi.
echo Ayrinti kurulum.log dosyasinda.
call :log_tail
goto hata_son

:hata_dogrulama
echo.
echo HATA: Paket kurulumu tamamlandi ancak cekirdek modullerden biri eksik.
echo Ayrinti kurulum.log dosyasinda.
call :log_tail
goto hata_son

:hata_degistir
echo.
echo HATA: Yeni sanal ortam devreye alinamadi.
echo JARVIS veya Python aciksa kapatip tekrar dene.
if exist "%OLDVENV%" if not exist "%VENV%" move "%OLDVENV%" "%VENV%" >>"%LOG%" 2>&1
call :log_tail
goto hata_son

:log_tail
if not exist "%LOG%" exit /b 0
echo.
echo --- Son kurulum satirlari ---
powershell -NoProfile -Command "Get-Content -LiteralPath '%LOG%' -Tail 25" 2>nul
exit /b 0

:hata_son
>>"%LOG%" echo KURULUM BASARISIZ - %date% %time%
echo.
echo Calisan eski .venv varsa korunmustur.
echo Log dosyasi: %LOG%
echo.
pause
exit /b 1
