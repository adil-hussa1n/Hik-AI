"""Database initialization, default seeding, integrity check, and SQLite backup/restore."""

from __future__ import annotations

import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database import session as db_session
from app.database.models import AIModel, Role, SystemSetting
from app.database.session import Base


async def init_db() -> None:
    """Create tables if needed and seed baseline roles, models, and settings."""
    async with db_session.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with db_session.AsyncSessionLocal() as session:
        await _seed_roles(session)
        await _seed_ai_models(session)
        await _seed_settings(session)
        await session.commit()


async def _seed_roles(session: AsyncSession) -> None:
    defaults = [
        ("admin", "Full system administrator", {"*": True}),
        ("operator", "Manage cameras, zones, events, and reviews", {"cameras": True, "events": True, "zones": True}),
        ("viewer", "Read-only live monitoring and event viewing", {"read": True}),
    ]
    for name, desc, perms in defaults:
        existing = await session.scalar(select(Role).where(Role.name == name))
        if not existing:
            session.add(Role(name=name, description=desc, permissions=perms))


async def _seed_ai_models(session: AsyncSession) -> None:
    models = [
        ("yolo26n", "yolo26", "fallback", "AGPL-3.0", "Nano low-resource edge fallback candidate", False),
        ("yolo26s", "yolo26", "primary", "AGPL-3.0", "Small primary continuous substream detection candidate", True),
        ("yolo26m", "yolo26", "verifier", "AGPL-3.0", "Medium asynchronous secondary verification candidate", False),
        ("yolo26l", "yolo26", "verifier", "AGPL-3.0", "Large optional advanced verification candidate", False),
        ("yolo26x", "yolo26", "offline_eval", "AGPL-3.0", "Extra-large offline accuracy evaluation candidate", False),
    ]
    for name, family, role, lic, desc, active in models:
        existing = await session.scalar(select(AIModel).where(AIModel.name == name))
        if not existing:
            session.add(
                AIModel(
                    name=name,
                    family=family,
                    role=role,
                    license=lic,
                    description=desc,
                    is_active=active,
                )
            )


async def _seed_settings(session: AsyncSession) -> None:
    settings = get_settings()
    defaults = {
        "timezone": {"value": settings.timezone},
        "retention": {"days": settings.retention_days, "max_storage_gb": settings.max_storage_gb},
        "inference": {
            "primary_model": settings.default_model,
            "backend": settings.default_inference_backend,
            "device": settings.default_device,
            "imgsz": settings.default_imgsz,
            "detection_fps": settings.default_detection_fps,
            "confidence": settings.default_confidence,
            "secondary_verification": True,
        },
        "evidence": {
            "pre_event_seconds": settings.pre_event_seconds,
            "post_event_seconds": settings.post_event_seconds,
            "compute_sha256": True,
        },
    }
    for key, val in defaults.items():
        existing = await session.scalar(select(SystemSetting).where(SystemSetting.key == key))
        if not existing:
            session.add(SystemSetting(key=key, value_json=val))


async def check_database_integrity(session: AsyncSession) -> dict:
    """Run SQLite PRAGMA quick_check or generic SELECT 1 health probe."""
    try:
        res = await session.execute(text("PRAGMA quick_check;"))
        row = res.scalar()
        return {"ok": row == "ok", "detail": str(row)}
    except Exception:
        await session.execute(text("SELECT 1"))
        return {"ok": True, "detail": "ok"}


def backup_sqlite_database(target_path: Path | None = None) -> Path:
    """Create an online atomic backup of the SQLite database."""
    settings = get_settings()
    db_path_str = settings.database_url.replace("sqlite+aiosqlite:///", "")
    src_path = Path(db_path_str)
    if target_path is None:
        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        target_path = settings.exports_dir / f"hik_ai_backup_{stamp}.db"
    target_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(src_path)) as src_conn, sqlite3.connect(str(target_path)) as dst_conn:
        src_conn.backup(dst_conn)
    return target_path


def restore_sqlite_database(backup_path: Path) -> None:
    """Restore SQLite database from a verified backup file."""
    if not backup_path.exists():
        raise FileNotFoundError(f"Backup file not found: {backup_path}")
    settings = get_settings()
    db_path_str = settings.database_url.replace("sqlite+aiosqlite:///", "")
    dst_path = Path(db_path_str)
    temp_copy = dst_path.with_suffix(".db.restore_tmp")
    shutil.copy2(backup_path, temp_copy)
    with sqlite3.connect(str(temp_copy)) as conn:
        check = conn.execute("PRAGMA integrity_check;").fetchone()
        if not check or check[0] != "ok":
            temp_copy.unlink(missing_ok=True)
            raise ValueError("Backup file failed SQLite integrity check.")
    shutil.move(str(temp_copy), str(dst_path))
