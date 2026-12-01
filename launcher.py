"""Independent startup supervisor. Run this instead of gui.py for automatic recovery.

Beklenmedik çıkışta (kod != 0) süreç yeniden başlatılır: sınırlı deneme, 5 sn ara.
Her çıkış `DATA_DIR/jarvis.log` dosyasına kod ve süreyle yazılır; böylece sessiz
ölümler (1 Aralık 2026, 26-31 dk sonra üç kez) sonraki turda izlenebilir kalır.
Kullanıcının bilinçli kapatması kod 0 ürettiği için yeniden başlatılmaz."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import time
import release_guard as guard
from release_guard import _record_failure

ROOT = Path(__file__).resolve().parent
BOOT_TIMEOUT = 120
STABLE_SECONDS = 5
DEPENDENCY_TIMEOUT = 30
RESTART_DELAY = 5.0
RESTART_LIMIT = 3
# Read-only import check; run_tests.bat reuses it without recovery or cleanup.
DEPENDENCY_IMPORTS = 'import psutil; from google import genai; import speech_recognition, sounddevice, requests'


def check_installation(project=ROOT, fallback=None):
    """Recover before dependency imports; keep Windows automatic repair support."""
    project = Path(project).resolve()
    guard.recover(project)
    if guard.pending(project):
        # A candidate must be supervised/rolled back, never repaired in place.
        return 0
    executable = guard.current_python(project, fallback or sys.executable)
    try:
        result = subprocess.run([executable, '-c', DEPENDENCY_IMPORTS],
            cwd=project, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=DEPENDENCY_TIMEOUT)
    except subprocess.TimeoutExpired:
        _record_failure('launcher.py:dependency_timeout')
        print('Bağımlılık kontrolü süre sınırını aştı; açılış durduruldu.')
        return 2
    if result.returncode:
        return 2
    return subprocess.call([executable, str(project / 'scripts' / 'kurulum_temizligi.py')], cwd=project)


def _markers_ready(markers, ident):
    try:
        return all((Path(markers) / name).read_text(encoding="utf-8") == ident for name in ('engine', 'web'))
    except OSError:
        # The engine may remove its marker between readiness and a read.
        return False


def _stop_child(child):
    """Do not leave a candidate writing files when shutdown is interrupted."""
    if child.poll() is not None:
        return
    try:
        child.terminate()
    except ProcessLookupError:
        pass
    try:
        child.wait(timeout=10)
    except subprocess.TimeoutExpired:
        try:
            child.kill()
        except ProcessLookupError:
            pass
        child.wait(timeout=10)


def _log_path(project):
    data = os.environ.get('JARVIS_DATA_DIR')
    return (Path(data) if data else Path.home() / '.jarvis') / 'jarvis.log'


def _log(project, message):
    """Çıkış kaydı: uygulamanın kendi günlüğüyle aynı dosya ve biçim."""
    try:
        path = _log_path(project)
        path.parent.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime('%Y-%m-%d %H:%M:%S') + ',%03d' % (int(time.time() * 1000) % 1000)
        with path.open('a', encoding='utf-8') as handle:
            handle.write(f'{stamp} INFO {message}\n')
    except OSError:
        pass


def _run_gui(project, executable, extra=()):
    """gui.py'yi çalıştır; kod 0 değilse sınırlı sayıda yeniden dene.

    Sessiz ölümü görünür kılar: her çıkış kodu süresiyle loglanır ve sınır
    aşıldığında kurtarmanın durduğu yazılır. Bilinçli kapatma (kod 0) tekrar
    başlatılmaz; aksi hâlde "Jarvis'i kapat" komutuyla yarışılırdı.
    """
    command = [executable, str(project / 'gui.py'), *extra]
    runs = RESTART_LIMIT + 1
    for attempt in range(1, runs + 1):
        started = time.monotonic()
        code = subprocess.call(command, cwd=project)
        seconds = time.monotonic() - started
        _log(project, f'Jarvis çıktı (kod={code}, süre={seconds:.0f} sn, deneme={attempt}/{runs})')
        if code == 0:
            return 0
        if attempt == runs:
            _log(project, f'Jarvis {RESTART_LIMIT} yeniden başlatmadan sonra hâlâ çıkıyor '
                          f'(kod={code}); otomatik kurtarma durduruldu.')
            return code
        time.sleep(RESTART_DELAY)
    return 0


def supervise(project=ROOT, fallback=None, *, timeout=BOOT_TIMEOUT, stable=STABLE_SECONDS):
    project = Path(project).resolve()
    guard.recover(project)
    item = guard.pending(project)
    executable = guard.current_python(project, fallback or sys.executable)
    if not item:
        return _run_gui(project, executable)
    if item['status'] != 'awaiting_start':
        raise RuntimeError('Geliştirme işlemi tamamlanmamış; yedek korunuyor.')
    with tempfile.TemporaryDirectory(prefix='jarvis-boot-') as markers:
        env = os.environ.copy()
        env.update(JARVIS_BOOT_MARKERS=markers, JARVIS_BOOT_ID=item['id'])
        try:
            child = subprocess.Popen([executable, str(project / 'gui.py'), '--guncellemesiz'], cwd=project, env=env)
        except OSError:
            _record_failure('launcher.py:candidate_start')
            child = None
        if child is not None:
            deadline = time.monotonic() + timeout
            healthy_since = None
            try:
                while child.poll() is None and time.monotonic() < deadline:
                    healthy = _markers_ready(markers, item['id'])
                    if healthy:
                        healthy_since = healthy_since or time.monotonic()
                        if time.monotonic() - healthy_since >= stable:
                            guard.confirm(project, item)
                            # Onaylanan sürümün çıkışı da izlenir; eskiden bu yol
                            # kod 1'i sessizce döndürüyordu (T97 kapsam açığı, T99).
                            code = child.wait()
                            _log(project, f'Güncellenmiş Jarvis çıktı (kod={code})')
                            if code == 0:
                                return 0
                            return _run_gui(project, executable, ('--guncellemesiz',))
                    else: healthy_since = None
                    time.sleep(0.1)
                if child.poll() is None:
                    _stop_child(child)
            except BaseException:
                _stop_child(child)
                raise
    guard.restore(project, item)
    print('Yeni sürüm sağlıklı açılmadı; önceki kaynaklar ve Python ortamı geri yüklendi.')
    executable = guard.current_python(project, fallback or sys.executable)
    return _run_gui(project, executable, ('--guncellemesiz',))


if __name__ == '__main__':
    try:
        sys.exit(check_installation() if '--check-installation' in sys.argv[1:] else supervise())
    except Exception as exc:
        _record_failure('launcher.py:startup')
        print('Güvenli başlatma durduruldu; yedek korundu:', type(exc).__name__, str(exc))
        sys.exit(1)
