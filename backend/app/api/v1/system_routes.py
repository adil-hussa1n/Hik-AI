"""System health, settings, backup, and live WebSocket routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_role
from app.auth.security import decode_access_token
from app.database.init_db import backup_sqlite_database, check_database_integrity
from app.database.models import SystemSetting, User
from app.database.session import get_db
from app.monitoring.system_health import get_system_health_snapshot
from app.streaming.manager import stream_manager, ws_hub

router = APIRouter(tags=["system"])


@router.get("/api/v1/system/health")
async def system_health(_: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    streams = stream_manager.list_states()
    snap = get_system_health_snapshot(streams)
    db_check = await check_database_integrity(db)
    snap["database"] = db_check
    snap["streams"] = streams
    return snap


@router.get("/api/v1/settings")
async def get_all_settings(_: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    rows = (await db.scalars(select(SystemSetting))).all()
    return {r.key: r.value_json for r in rows}


@router.put("/api/v1/settings/{key}")
async def update_setting(
    key: str,
    value: dict,
    _: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = await db.get(SystemSetting, key)
    if not row:
        row = SystemSetting(key=key, value_json=value)
        db.add(row)
    else:
        row.value_json = value
    await db.commit()
    return {"key": key, "value": value}


@router.post("/api/v1/system/backup")
async def create_backup(_: User = Depends(require_role("admin"))) -> dict:
    try:
        path = backup_sqlite_database()
        return {"backup_path": str(path), "size_bytes": path.stat().st_size}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Backup failed: {exc}") from exc


@router.websocket("/api/v1/ws/live")
async def live_websocket(websocket: WebSocket, token: str = ""):
    if not token:
        await websocket.close(code=4401)
        return
    try:
        decode_access_token(token)
    except Exception:
        await websocket.close(code=4401)
        return

    await ws_hub.connect(websocket)
    try:
        await websocket.send_json({"type": "snapshot", "data": stream_manager.list_states()})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await ws_hub.disconnect(websocket)
    except Exception:
        await ws_hub.disconnect(websocket)
