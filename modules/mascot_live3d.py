"""Primary live 3D presentation; engine remains the sole authority."""
import json
import logging
import os
from pathlib import Path
import subprocess
import secrets
import socket
import time
import sys
import threading
from modules.diagnostics import record_failure as _record_failure
from modules import mascot_audio_meter
from modules.mascot_office import OfficeRequests

_STATES = frozenset(("idle", "listening", "thinking", "working", "speaking", "greeting"))
_surface = None
_lock = threading.RLock()


def frame(runtime, visible=None, reply=None):
    state = getattr(runtime.hub, "state", "idle")
    if state not in _STATES or runtime.engine.flags.get("sleep"):
        state = "idle"
    level = mascot_audio_meter.aperture() if state == "speaking" and runtime.engine.flags.get("speak", True) else 0.0
    data = {"v": 1, "kind": "state", "state": state, "mouthLevel": round(level, 3),
            "micEnabled": bool(runtime.engine.flags.get("mic", True)),
            "soundEnabled": bool(runtime.engine.flags.get("speak", True))}
    pc_profile = getattr(runtime.engine, 'pc_profile', None)
    if callable(pc_profile):
        owner = getattr(pc_profile(), 'slug', None)
        if isinstance(owner,str) and owner:
            data['owner'] = owner
    # MASCOT_V53_CAPTION: use audible text from the single VoiceLane, never history.
    if state == "speaking" and runtime.engine.flags.get("speak", True):
        try:
            from modules import voice_runtime
            lane = voice_runtime.active()
            caption = lane.mascot_caption(runtime.engine.pc_profile().slug) if lane is not None else None
            if caption:
                data["speech"] = caption
        except Exception:
            _record_failure("mascot_live3d:caption")
    if reply and not runtime.engine.flags.get("speak", True):
        data["reply"] = reply
    if visible is not None:
        data["visible"] = bool(visible)
    return (json.dumps(data) + "\n").encode("ascii")


def installation():
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) / "Jarvis" / "live3d" if local else None


class SilentCaption:
    """MASCOT_V61_REPLY: consume fresh PC assistant events, not stored history."""
    def __init__(self):
        self.context = None
        self.value = None
        self.until = 0.0
        self.seq = 0

    def poll(self, runtime, events, visible, now=None, wall=None):
        import queue
        import time
        now = time.monotonic() if now is None else now
        wall = time.time() if wall is None else wall
        owner = runtime.engine.pc_profile().slug
        enabled = bool(visible and not runtime.engine.flags.get("speak", True)
                       and not runtime.engine.flags.get("sleep"))
        context = (owner, enabled)
        if context != self.context:
            self.value = None
            self.context = context
        # Hub desktop subscription has a bounded queue. Drain only current events.
        for _ in range(512):
            try:
                msg = events.get_nowait()
            except queue.Empty:
                break
            if not isinstance(msg, dict):
                continue
            if msg.get("k") == "reconcile":
                self.value = None
                continue
            if not enabled or msg.get("user") != owner:
                continue
            if msg.get("k") == "user":
                self.value = None
                continue
            stamp = msg.get("ts")
            text = msg.get("t")
            if (msg.get("k") != "assistant" or not isinstance(text, str)
                    or not text.strip() or type(stamp) not in (int, float)
                    or not -1 <= wall - stamp <= 3):
                continue
            text = text.strip()
            self.seq += 1
            self.value = {"id": "reply-" + str(self.seq),
                          "text": text[:360] + ("…" if len(text) > 360 else "")}
            self.until = now + min(20, max(6, len(text) / 18))
        if not enabled or now >= self.until:
            self.value = None
        return self.value


def _accept_parent(listener, token, deadline):
    """Accept only the launched Electron instance; do not rely on GUI stdio."""
    expected = (token + "\n").encode("ascii")
    while time.monotonic() < deadline:
        listener.settimeout(max(0.001, deadline - time.monotonic()))
        connection, _ = listener.accept()
        try:
            connection.settimeout(min(2, max(0.001, deadline - time.monotonic())))
            received = bytearray()
            while len(received) < len(expected):
                part = connection.recv(len(expected) - len(received))
                if not part:
                    break
                received.extend(part)
            if secrets.compare_digest(received, expected):
                connection.settimeout(None)
                return connection
        except OSError:
            pass
        connection.close()
    raise TimeoutError("Maskot IPC baglantisi zaman asimina ugradi")


def _close_channel(channel):
    try:
        channel.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    channel.close()


class Surface:
    def __init__(self, runtime, process, channel):
        self.runtime, self.process, self.channel = runtime, process, channel
        self.ready = threading.Event()
        self.startup_done = threading.Event()
        self.stopped = threading.Event()
        self.visible = runtime.config.load_settings().get("widget_on", True) is not False
        self.active = False
        self._talk = None
        self._write_lock = threading.Lock()
        self.office = OfficeRequests(runtime, self._write, self.stopped)
        self.native_console = False  # MASCOT_V55_NATIVE

    def _write(self, payload):
        with self._write_lock:
            if self.stopped.is_set():
                return
            self.channel.sendall(payload)

    def is_visible(self):
        return self.visible and not self.stopped.is_set()

    def set_visible(self, visible):
        self.visible = bool(visible)

    def toggle(self):
        self.set_visible(not self.visible)

    def reveal_native(self):
        # Old Electron builds do not understand this command. Keep recovery available.
        if not self.native_console or not self.active or self.stopped.is_set() or self.process.poll() is not None:
            return False
        try:
            self.set_visible(True)
            self._write(b'{"v":1,"kind":"reveal_chat"}\n')
            return not self.stopped.is_set()
        except (OSError, ValueError):
            return False

    def reveal_card(self):
        self.set_visible(True)
        self.runtime._show_main()

    def dispatch(self, kind):
        if kind == "ready_v55":
            self.native_console = True
            return
        if kind == "ready":
            self.ready.set()
            self.startup_done.set()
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
        reader = None
        try:
            reader = self.channel.makefile("rb")
            while not self.stopped.is_set():
                raw = reader.readline(131073)
                if not raw:
                    break
                # Ignore Electron startup blank lines, not JSON frames.
                if not raw.strip():
                    continue
                if not raw.endswith(b"\n") or len(raw) > 131072:
                    # Discard a whole oversized frame; never interpret its tail as a command.
                    while raw and not raw.endswith(b"\n"):
                        raw = reader.readline(131073)
                    continue
                try:
                    data = json.loads(raw)
                    if isinstance(data, dict) and data.get("v") == 1:
                        if data.get("kind") == "office_request":
                            if self.active and not self.stopped.is_set():
                                self.office.request(data)
                        else:
                            self.dispatch(data.get("kind"))
                except (ValueError, TypeError, RuntimeError):
                    _record_failure("mascot_live3d:input")
        except OSError:
            _record_failure("mascot_live3d:read")
        finally:
            self.stopped.set()
            if self._talk is not None:
                self._talk[0].set()
            self.startup_done.set()
            if reader is not None:
                reader.close()
            _close_channel(self.channel)
            if self.active and getattr(self.runtime, "_mascot", None) is self:
                mascot_audio_meter.enable(False)
                self.runtime._mascot = None
                if not self.runtime.engine.stop_event.is_set():
                    self.runtime._show_main()

    def pump(self):
        last = None
        ticks = 30
        events = None
        captions = SilentCaption()
        try:
            try:
                events = self.runtime.hub.subscribe(desktop=True)
            except Exception:
                _record_failure("mascot_live3d:reply_subscribe")
            while not self.stopped.is_set() and self.process.poll() is None:
                reply = None
                if events is not None:
                    try:
                        reply = captions.poll(self.runtime, events, self.visible and self.active)
                    except Exception:
                        _record_failure("mascot_live3d:reply")
                        captions.value = None
                payload = frame(self.runtime, self.visible, reply)
                speaking = b'"state": "speaking"' in payload
                if speaking or payload != last or ticks >= 30:
                    self._write(payload)
                    last, ticks = payload, 0
                ticks += 1
                self.stopped.wait(1 / 30)
        except (OSError, ValueError):
            pass
        finally:
            if events is not None:
                self.runtime.hub.unsubscribe(events, desktop=True)
            try:
                self.channel.shutdown(socket.SHUT_WR)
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
        _close_channel(self.channel)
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
        log = logging.getLogger("jarvis")
        root = installation()
        if root is None:
            log.warning("Maskot: LOCALAPPDATA bulunamadi.")
            return False
        # Synchronize only tracked UI payload from the current checkout. Never install npm on startup.
        try:
            from desktop.live3d.backend.deploy_ui import deploy, verify_dependencies
            verify_dependencies(root)
            deploy(root)
        except (OSError, ValueError, KeyError, TypeError):
            _record_failure("mascot_live3d:runtime_preflight")
            return False
        exe = root / "node_modules" / "electron" / "dist" / "electron.exe"
        required = (exe, root / "main.cjs", root / "parent-state.cjs",
                    root / "assets" / "model_glb.glb", root / "node_modules" / "three" / "build" / "three.module.js")
        missing = [p.name for p in required if not p.is_file()]
        if missing:
            log.warning("Maskot: gerekli dosyalar eksik: %s", ", ".join(missing))
            return False
        env = os.environ.copy()
        env.pop("ELECTRON_RUN_AS_NODE", None)
        # One private loopback channel preserves the existing JSON protocol
        # independently of Windows GUI console handles.
        token = secrets.token_hex(32)
        deadline = time.monotonic() + 30
        process = channel = None
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen(4)
                env["JARVIS_MASCOT_PORT"] = str(listener.getsockname()[1])
                env["JARVIS_MASCOT_TOKEN"] = token
                env["ELECTRON_ENABLE_LOGGING"] = "1"
                with (root / "mascot-startup.log").open("wb") as diagnostic:
                    process = subprocess.Popen([str(exe), str(root), "--jarvis-parent"],
                        cwd=str(root), stdin=subprocess.DEVNULL, stdout=diagnostic,
                        stderr=diagnostic, env=env)
                channel = _accept_parent(listener, token, deadline)
            surface = Surface(runtime, process, channel)
        except Exception:
            _record_failure("mascot_live3d:connect")
            if channel is not None:
                _close_channel(channel)
            if process is not None and process.poll() is None:
                process.terminate()
            return False
        threading.Thread(target=surface.read, name="jarvis-live3d-input", daemon=True).start()
        threading.Thread(target=surface.pump, name="jarvis-live3d-state", daemon=True).start()
        if (not surface.startup_done.wait(max(0, deadline - time.monotonic()))
                or not surface.ready.is_set() or surface.stopped.is_set() or process.poll() is not None):
            log.warning("Maskot: renderer hazir degil (exit=%s); tanı: %s",
                        process.poll(), root / "mascot-startup.log")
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
