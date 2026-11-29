"""Opt-in live 3D acceptance companion. Presentation only, no HTTP or engine ownership."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

_STATES = frozenset(("idle", "listening", "thinking", "working", "speaking", "greeting"))
_process = None
_stop = threading.Event()
_lock = threading.Lock()


def frame(runtime):
    state = getattr(runtime.hub, "state", "idle")
    if state not in _STATES or runtime.engine.flags.get("sleep"):
        state = "idle"
    return (json.dumps({"v": 1, "kind": "state", "state": state}) + "\n").encode("ascii")


def registration():
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return None
    path = Path(local) / "Jarvis" / "live3d-path.txt"
    if not path.is_file():
        return None
    value = path.read_text(encoding="utf-8-sig").strip()
    if not value:
        return None
    root = Path(value)
    if not root.is_absolute():
        raise ValueError("Live 3D path must be absolute")
    return root.resolve()


def _pump(runtime, process):
    last = None
    ticks = 10
    try:
        while not _stop.is_set() and process.poll() is None:
            payload = frame(runtime)
            if payload != last or ticks >= 10:
                process.stdin.write(payload)
                process.stdin.flush()
                last, ticks = payload, 0
            ticks += 1
            _stop.wait(0.1)
    except (OSError, ValueError):
        pass
    finally:
        try:
            process.stdin.close()
        except (OSError, ValueError):
            pass


def start(runtime):
    """Explicitly installed local preview only; old primary UI remains intact."""
    global _process
    if sys.platform != "win32":
        return False
    with _lock:
        if _process is not None and _process.poll() is None:
            return True
        root = registration()
        if root is None:
            return False
        executable = root / "node_modules" / "electron" / "dist" / "electron.exe"
        if not all(p.is_file() for p in (executable, root / "main.cjs",
                root / "parent-state.cjs", root / "assets" / "model_glb.glb",
                root / "node_modules" / "three" / "build" / "three.module.js")):
            return False
        env = os.environ.copy()
        env.pop("ELECTRON_RUN_AS_NODE", None)
        _stop.clear()
        _process = subprocess.Popen([str(executable), str(root), "--jarvis-parent"],
            cwd=str(root), stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, env=env)
        threading.Thread(target=_pump, args=(runtime, _process),
            name="jarvis-live3d-state", daemon=True).start()
        return True


def stop():
    global _process
    with _lock:
        _stop.set()
        process, _process = _process, None
        if process is not None and process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
            except OSError:
                pass
