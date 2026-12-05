"""Serialize release tests that share the OS account's desktop and audio claims."""
from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from contextlib import ExitStack, contextmanager
from pathlib import Path

from modules import resource_leases

CACHE_DIR_NAME = "validation-cache"
_RELEASE_SUITE_KEY = resource_leases.resource_key(
    "command", hashlib.sha256(b"jarvis.release-validation").hexdigest(),
)
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache",
             ".backups", "backups", ".gradle", "build", ".claude"}


def root_dir() -> Path:
    # Çağrı anında okunur: sürüm doğrulaması komut başına kendi klasörünü verir.
    from config import DATA_DIR
    return Path(os.environ.get("JARVIS_DATA_DIR") or DATA_DIR)


@contextmanager
def only_one_run(*, wait_seconds: float = 0.0):
    """Yield False if the shared release-suite claim cannot be taken in time."""
    from config import os_account_data_dir

    if not 0 <= wait_seconds <= 3600:
        raise ValueError("Doğrulama kilidi sınırları dışında.")
    folder = os_account_data_dir() / "validation-claims"
    folder.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + wait_seconds
    with ExitStack() as claims:
        while True:
            try:
                claims.enter_context(resource_leases.process_resource_claim(folder, _RELEASE_SUITE_KEY))
            except resource_leases.LeaseConflict:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    yield False
                    return
                time.sleep(min(2.0, remaining))
            else:
                break
        yield True


def tree_digest(root: Path, python: str = "") -> str:
    """Identity of one validated unit: sources, tests, contract files and interpreter."""
    digest = hashlib.sha256()
    digest.update(str(python or "").encode("utf-8"))
    digest.update(b"\0")
    base = Path(root)
    for path in sorted(base.rglob("*"), key=lambda item: item.as_posix().casefold()):
        if not path.is_file() or SKIP_DIRS.intersection(path.relative_to(base).parts):
            continue
        try:
            payload = path.read_bytes()
        except OSError:
            continue
        digest.update(path.relative_to(base).as_posix().encode("utf-8", "surrogatepass"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(payload).digest())
    return digest.hexdigest()


def _cache_path(key: str) -> Path:
    folder = root_dir() / CACHE_DIR_NAME
    folder.mkdir(parents=True, exist_ok=True)
    return folder / (key + ".json")


def cached_verdict(key: str) -> str | None:
    """Return the remembered log tail of a PASS for this exact tree, or None."""
    try:
        data = json.loads(_cache_path(key).read_text(encoding="utf-8") or "{}")
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("ok") is not True:
        return None
    return str(data.get("log") or "")


def remember_verdict(key: str, ok: bool, log: str) -> None:
    """Store only successes; a failure must always be re-earned by a real run."""
    if ok is not True:
        return
    path = _cache_path(key)
    temporary = path.with_suffix(".tmp-" + uuid.uuid4().hex)
    try:
        temporary.write_text(json.dumps({"ok": True, "log": log[-4000:],
                                         "at": time.time()}, ensure_ascii=False),
                              encoding="utf-8")
        os.replace(temporary, path)
    except OSError:
        temporary.unlink(missing_ok=True)
