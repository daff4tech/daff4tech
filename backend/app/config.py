import json
import os
from pathlib import Path
from typing import Dict, Optional

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
DATA_DIR = Path(os.environ.get("STUDIO_DATA_DIR", str(BACKEND_DIR / "data"))).resolve()
PROJECTS_DIR = DATA_DIR / "projects"
MODELS_DIR = Path(os.environ.get("STUDIO_MODELS_DIR", str(ROOT_DIR / "models"))).resolve()
SECRETS_FILE = DATA_DIR / ".secrets.json"
DB_PATH = DATA_DIR / "studio.db"
FRONTEND_DIST_DIR = ROOT_DIR / "frontend" / "dist"

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB
ALLOWED_UPLOAD_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".wav", ".mp3", ".ogg", ".mp4", ".srt", ".vtt", ".json"}
FFMPEG_TIMEOUT_SEC = 180
API_TIMEOUT_SEC = 45


def ensure_directories() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)


def safe_project_dir(project_id: str) -> Path:
    ensure_directories()
    clean_id = "".join(c for c in project_id if c.isalnum() or c in "-_")
    if not clean_id or clean_id != project_id:
        raise ValueError("Invalid project identifier")
    target = (PROJECTS_DIR / clean_id).resolve()
    if not str(target).startswith(str(PROJECTS_DIR)):
        raise ValueError("Path traversal blocked")
    (target / "assets").mkdir(parents=True, exist_ok=True)
    (target / "renders").mkdir(parents=True, exist_ok=True)
    (target / "temp").mkdir(parents=True, exist_ok=True)
    return target


def safe_resolve_under(base_dir: Path, candidate: Path) -> Path:
    resolved_base = base_dir.resolve()
    resolved_target = candidate.resolve()
    if resolved_target != resolved_base and not str(resolved_target).startswith(str(resolved_base) + os.sep):
        raise ValueError("Access outside storage root is forbidden")
    return resolved_target


def _read_secrets_file() -> Dict[str, str]:
    ensure_directories()
    if not SECRETS_FILE.exists():
        return {}
    try:
        data = json.loads(SECRETS_FILE.read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in data.items() if isinstance(v, str)}
    except Exception:
        return {}


def _write_secrets_file(secrets: Dict[str, str]) -> None:
    ensure_directories()
    SECRETS_FILE.write_text(json.dumps(secrets, indent=2), encoding="utf-8")
    try:
        os.chmod(SECRETS_FILE, 0o600)
    except OSError:
        pass


def get_secret(key_name: str) -> Optional[str]:
    env_val = os.environ.get(key_name)
    if env_val and env_val.strip():
        return env_val.strip()
    secrets = _read_secrets_file()
    val = secrets.get(key_name)
    return val.strip() if val and val.strip() else None


def set_secret(key_name: str, value: Optional[str]) -> None:
    secrets = _read_secrets_file()
    if value is None or not value.strip():
        secrets.pop(key_name, None)
    else:
        secrets[key_name] = value.strip()
    _write_secrets_file(secrets)


def mask_secret(val: Optional[str]) -> Optional[str]:
    if not val:
        return None
    if len(val) <= 6:
        return "••••"
    return f"••••{val[-4:]}"
