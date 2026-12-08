"""Pytest fixtures for HIK-AI backend tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    storage = tmp_path / "storage"
    models = tmp_path / "models"
    datasets = tmp_path / "datasets"
    db_file = storage / "test_hik_ai.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("STORAGE_ROOT", str(storage))
    monkeypatch.setenv("MODELS_ROOT", str(models))
    monkeypatch.setenv("DATASETS_ROOT", str(datasets))
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-for-pytest-only-32-chars")

    from app.core.config import get_settings

    get_settings.cache_clear()
    settings = get_settings()
    settings.ensure_directories()
    yield
    get_settings.cache_clear()
