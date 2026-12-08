"""Core configuration for HIK-AI."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings loaded from environment and .env file."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "HIK-AI"
    app_env: str = "development"
    timezone: str = "Asia/Dhaka"

    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    jwt_secret_key: str = "CHANGE_ME_LOCAL_DEV_SECRET_ONLY"
    access_token_expire_minutes: int = 720
    credential_fallback_key: str = ""

    database_url: str = Field(
        default=f"sqlite+aiosqlite:///{(PROJECT_ROOT / 'storage' / 'hik_ai.db').as_posix()}"
    )

    storage_root: Path = PROJECT_ROOT / "storage"
    models_root: Path = PROJECT_ROOT / "ai" / "models"
    datasets_root: Path = PROJECT_ROOT / "datasets"
    cache_root: Path = PROJECT_ROOT / ".cache"

    # AI defaults (initial benchmark configuration for Intel laptop)
    default_model: str = "yolo26s"
    default_inference_backend: str = "openvino"
    default_device: str = "AUTO"
    default_confidence: float = 0.40
    default_detection_fps: float = 4.0
    default_imgsz: int = 640

    # Evidence & retention defaults
    pre_event_seconds: int = 5
    post_event_seconds: int = 10
    retention_days: int = 30
    max_storage_gb: float = 50.0

    # Notifications
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    telegram_send_snapshots: bool = False

    mqtt_enabled: bool = False
    mqtt_broker_host: str = ""
    mqtt_broker_port: int = 1883
    mqtt_username: str = ""
    mqtt_password: str = ""
    mqtt_topic_prefix: str = "hik_ai"

    smtp_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_to: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def snapshots_dir(self) -> Path:
        return self.storage_root / "snapshots"

    @property
    def recordings_dir(self) -> Path:
        return self.storage_root / "recordings"

    @property
    def exports_dir(self) -> Path:
        return self.storage_root / "exports"

    @property
    def logs_dir(self) -> Path:
        return self.storage_root / "logs"

    def ensure_directories(self) -> None:
        """Create required local directories and route AI caches onto project drive."""
        for path in (
            self.storage_root,
            self.snapshots_dir,
            self.recordings_dir,
            self.exports_dir,
            self.logs_dir,
            self.models_root,
            self.datasets_root,
            self.cache_root / "ultralytics",
            self.cache_root / "torch",
        ):
            path.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("YOLO_CONFIG_DIR", str(self.cache_root / "ultralytics"))
        os.environ.setdefault("TORCH_HOME", str(self.cache_root / "torch"))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
