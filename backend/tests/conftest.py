import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    data_dir = tmp_path / "studio_data"
    models_dir = tmp_path / "studio_models"
    data_dir.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("STUDIO_DATA_DIR", str(data_dir))
    monkeypatch.setenv("STUDIO_MODELS_DIR", str(models_dir))

    # Reload config paths for isolated test storage
    import backend.app.config as cfg
    import backend.app.db.database as db
    import backend.app.services.hardware as hw
    import backend.app.providers.speech_providers as sp

    cfg.DATA_DIR = data_dir
    cfg.PROJECTS_DIR = data_dir / "projects"
    cfg.MODELS_DIR = models_dir
    cfg.SECRETS_FILE = data_dir / ".secrets.json"
    cfg.DB_PATH = data_dir / "studio.db"
    db.DB_PATH = cfg.DB_PATH
    hw.DATA_DIR = data_dir
    hw.MODELS_DIR = models_dir
    sp.MODELS_DIR = models_dir

    db.init_db(cfg.DB_PATH)
    from backend.app.providers.registry import provider_registry
    provider_registry.seed_defaults()

    from backend.app.main import app

    with TestClient(app) as tc:
        yield tc
