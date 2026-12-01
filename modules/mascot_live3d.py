"""Primary live 3D presentation; engine remains the sole authority."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from modules.diagnostics import record_failure
from modules import mascot_audio_meter

_STATES = frozenset(("idle", "listening", "thinking", "working", "speaking", "greeting"))
_surface = None
_lock = threading.RLock()


def frame(runtime, visible=None):
    state = getattr(runtime.hub, "state", "idle")
    if state not in _STATES or runtime.engine.flags.get("sleep"):
        state = "idle"
    level = mascot_audio_meter.aperture() if state == "speaking" and runtime.engine.flags.get("speak", True) else 0.0
    data = {"v": 1, "kind": "state", "state": state, "mouthLevel": round(level, 3)}
    if visible is not None:
        data["visible"] = bool(visible)
    return (json.dumps(data) + "\n").encode("ascii")


def installation():
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) / "Jarvis" / "live3d" if local else None


class Surface:
    def __init__(self, runtime, process):
        self.runtime, self.process = runtime, process
        self.ready = threading.Event()
        self.stopped = threading.Event()
        self.visible = runtime.config.load_settings().get("widget_on", True) is not False
        self.active = False
        self._talk = None

    def is_visible(self):
        return self.visible and not self.stopped.is_set()

    def set_visible(self, visible):
        self.visible = bool(visible)

    def toggle(self):
        self.set_visible(not self.visible)

    def reveal_card(self):
        self.set_visible(True)
        self.runtime._show_main()

    def dispatch(self, kind):
        if kind == "ready":
            self.ready.set()
            return
        if not self.active or self.stopped.is_set():
            return
        if kind == "talk":
            if self._talk is not None and not self._talk[1].is_set():
                self._talk[0].set()
                return
            self._talk = None
            finish, done = threading.Event(), threading.Event()
            if self.runtime.bridge.listen_once(finish=finish, done=done):
                self._talk = (finish, done)
        elif kind == "console":
            self.reveal_card()
        elif kind in ("mic", "speak"):
            self.runtime.bridge.set_flag(kind, not self.runtime.engine.flags.get(kind, True))
        elif kind == "hide":
            if getattr(self.runtime, "_tray", None):
                self.runtime.bridge.widget_set(False)
            else:
                self.runtime._show_main()

    def read(self):
        try:
            while not self.stopped.is_set():
                raw = self.process.stdout.readline(4096)
                if not raw:
                    break
                # Electron açılışta stdout'a boş bir CRLF satırı yazıyor (\r\n); bu bir
                # mesaj değil. JSON hatası sayılırsa her açılışta log'a sahte bir
                # "mascot_live3d:input" ERROR'ı ve Traceback düşüyor (1 Aralık canlı bulgusu).
                if not raw.strip():
                    continue
                if not raw.endswith(b"\n"):
                    continue
                try:
                    data = json.loads(raw)
                    if isinstance(data, dict) and data.get("v") == 1:
                        self.dispatch(data.get("kind"))
                except (ValueError, TypeError, RuntimeError):
                    record_failure("mascot_live3d:input")
        except OSError:
            record_failure("mascot_live3d:read")
        finally:
            self.stopped.set()
            if self._talk is not None:
                self._talk[0].set()
            self.ready.set()
            if self.active and getattr(self.runtime, "_mascot", None) is self:
                mascot_audio_meter.enable(False)
                self.runtime._mascot = None
                if not self.runtime.engine.stop_event.is_set():
                    self.runtime._show_main()

    def pump(self):
        last = None
        ticks = 30
        try:
            while not self.stopped.is_set() and self.process.poll() is None:
                payload = frame(self.runtime, self.visible)
                speaking = b'"state": "speaking"' in payload
                if speaking or payload != last or ticks >= 30:
                    self.process.stdin.write(payload)
                    self.process.stdin.flush()
                    last, ticks = payload, 0
                ticks += 1
                self.stopped.wait(1 / 30)
        except (OSError, ValueError):
            pass
        finally:
            try:
                self.process.stdin.close()
            except (OSError, ValueError):
                pass

    def close(self):
        if self.active:
            mascot_audio_meter.enable(False)
        self.active = False
        self.stopped.set()
        if self._talk is not None:
            self._talk[0].set()
        if getattr(self.runtime, "_mascot", None) is self:
            self.runtime._mascot = None
        if self.process.poll() is None:
            try:
                self.process.terminate()
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
            except OSError:
                pass


def start(runtime, *, default=False):
    global _surface
    if sys.platform != "win32" or runtime.config.load_settings().get("mascot_window", default) is not True:
        return False
    with _lock:
        if _surface and _surface.active and _surface.process.poll() is None:
            return True
        root = installation()
        if root is None:
            return False
        exe = root / "node_modules" / "electron" / "dist" / "electron.exe"
        required = (exe, root / "main.cjs", root / "parent-state.cjs",
                    root / "assets" / "model_glb.glb", root / "node_modules" / "three" / "build" / "three.module.js")
        if not all(p.is_file() for p in required):
            return False
        env = os.environ.copy()
        env.pop("ELECTRON_RUN_AS_NODE", None)
        process = subprocess.Popen([str(exe), str(root), "--jarvis-parent"], cwd=str(root),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
        surface = Surface(runtime, process)
        threading.Thread(target=surface.read, name="jarvis-live3d-input", daemon=True).start()
        threading.Thread(target=surface.pump, name="jarvis-live3d-state", daemon=True).start()
        if not surface.ready.wait(15) or surface.stopped.is_set() or process.poll() is not None:
            surface.close()
            return False
        runtime._mascot = surface
        surface.active = True
        mascot_audio_meter.enable(True)
        if surface.stopped.is_set():
            surface.close()
            return False
        _surface = surface
        return True


def stop():
    global _surface
    with _lock:
        if _surface is not None:
            _surface.close()
            _surface = None
