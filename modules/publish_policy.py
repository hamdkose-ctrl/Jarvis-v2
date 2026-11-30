"""Yayın ve güncellemenin ortak kaynak dosya politikası; yerel çıktılar dışarıda kalır."""
import fnmatch
from pathlib import PurePosixPath

ALLOWED_EXTENSIONS = {".py", ".js", ".html", ".css", ".md", ".txt", ".json", ".bat", ".toml", ".yaml", ".yml", ".java", ".gradle", ".properties", ".xml", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".woff2", ".ico", ".jar"}
SKIP_PARTS = {".venv_install", ".venv_backup", ".jarvis", ".claude", "models", ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", "backups", ".backups", ".gradle", "build", ".idea", "tmp"}
SKIP_NAMES = {".env", "settings.json", "gemini_key.txt", "groq_key.txt", "github_token.txt", "phone_token.txt", "local.properties", "chat_sessions.json", "requests.json"}
LOCAL_ONLY_PARTS = {".v2_kontrol_gecici", ".ruff_cache", ".claude-mem", "JarvisAndroid"}
LOCAL_ONLY_NAMES = ("v2_kabul_sonucu*.json", "*.yeni")
LOCAL_ONLY_PATHS = {"desktop/live3d/world-map.js"}
DESKTOP_SOURCE_SUFFIXES = {".cjs", ".mjs"}
DESKTOP_ASSET_SUFFIXES = {".glb", ".fbx"}


def is_publishable_path(rel: str) -> bool:
    pp = PurePosixPath(rel.replace("\\", "/"))
    path = pp.as_posix()
    if pp.is_absolute() or ".." in pp.parts or ":" in path or path in LOCAL_ONLY_PATHS:
        return False
    suffix = pp.suffix.lower()
    desktop_source = pp.parts[:2] == ("desktop", "live3d") and suffix in DESKTOP_SOURCE_SUFFIXES
    desktop_asset = pp.parent.as_posix() == "desktop/live3d/assets" and suffix in DESKTOP_ASSET_SUFFIXES
    return (not any(fnmatch.fnmatch(pp.name, pattern) for pattern in LOCAL_ONLY_NAMES)
            and not any(part in LOCAL_ONLY_PARTS | SKIP_PARTS for part in pp.parts)
            and pp.name not in SKIP_NAMES and not pp.name.startswith(".env.")
            and (suffix in ALLOWED_EXTENSIONS or desktop_source or desktop_asset
                 or pp.name in {".gitignore", ".gitattributes"}
                 or path == "modules/desktop_uia.ps1"))

