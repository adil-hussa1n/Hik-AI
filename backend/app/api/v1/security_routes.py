"""Detection zones, security rules, security events, evidence downloads, and notifications API."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.v1.camera_routes import build_runtime_config
from app.auth.dependencies import get_current_user, require_role, write_audit_log
from app.cameras.credentials import get_credential_store
from app.core.config import get_settings
from app.database.models import (
    Camera,
    DetectionZone,
    EventEvidence,
    EventReview,
    NotificationConfig,
    NotificationDelivery,
    SecurityEvent,
    SecurityRule,
    User,
)
from app.database.session import get_db
from app.evidence.recorder import enforce_retention_policy
from app.notifications.service import notification_dispatcher
from app.schemas.api import (
    EventReviewRequest,
    NotificationConfigUpsert,
    RuleCreateRequest,
    ZoneCreateRequest,
)
from app.streaming.manager import stream_manager

router = APIRouter(tags=["security"])


async def _reload_camera_worker(camera_id: int, db: AsyncSession) -> None:
    cam = await db.scalar(
        select(Camera).options(selectinload(Camera.zones), selectinload(Camera.rules)).where(Camera.id == camera_id)
    )
    if cam and cam.is_enabled:
        stream_manager.start_camera(await build_runtime_config(cam))


# ---------------------------------------------------------------------------
# Zones & Rules
# ---------------------------------------------------------------------------


@router.get("/api/v1/zones")
async def list_zones(
    camera_id: int | None = None,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    stmt = select(DetectionZone).order_by(DetectionZone.id.asc())
    if camera_id is not None:
        stmt = stmt.where(DetectionZone.camera_id == camera_id)
    rows = (await db.scalars(stmt)).all()
    return [
        {
            "id": z.id,
            "camera_id": z.camera_id,
            "name": z.name,
            "zone_type": z.zone_type,
            "shape_type": z.shape_type,
            "points": z.points,
            "direction": z.direction,
            "confidence_override": z.confidence_override,
            "priority": z.priority,
            "schedule": z.schedule,
            "is_enabled": z.is_enabled,
            "color": z.color,
        }
        for z in rows
    ]


@router.post("/api/v1/zones", status_code=status.HTTP_201_CREATED)
async def create_zone(
    body: ZoneCreateRequest,
    user: User = Depends(require_role("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cam = await db.get(Camera, body.camera_id)
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    zone = DetectionZone(
        camera_id=body.camera_id,
        name=body.name.strip(),
        zone_type=body.zone_type,
        shape_type=body.shape_type,
        points=[p.model_dump() for p in body.points],
        direction=body.direction,
        confidence_override=body.confidence_override,
        priority=body.priority,
        schedule=body.schedule,
        is_enabled=body.is_enabled,
        color=body.color,
    )
    db.add(zone)
    await db.flush()

    # Automatically create matching rule for intrusion / line_crossing / presence zones
    rule_type_map = {
        "intrusion": "intrusion",
        "line": "line_crossing",
        "presence": "human_presence",
    }
    if body.zone_type in rule_type_map:
        db.add(
            SecurityRule(
                camera_id=body.camera_id,
                zone_id=zone.id,
                name=f"{zone.name} ({body.zone_type})",
                rule_type=rule_type_map[body.zone_type],
                severity=body.priority,
                schedule=body.schedule,
                is_enabled=body.is_enabled,
            )
        )
    await db.commit()
    await _reload_camera_worker(body.camera_id, db)
    return {"id": zone.id, "name": zone.name, "camera_id": zone.camera_id}


@router.delete("/api/v1/zones/{zone_id}")
async def delete_zone(
    zone_id: int,
    _: User = Depends(require_role("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    zone = await db.get(DetectionZone, zone_id)
    if not zone:
        raise HTTPException(status_code=404, detail="Zone not found.")
    cam_id = zone.camera_id
    await db.delete(zone)
    await db.commit()
    await _reload_camera_worker(cam_id, db)
    return {"deleted": True, "zone_id": zone_id}


@router.get("/api/v1/rules")
async def list_rules(
    camera_id: int | None = None,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    stmt = select(SecurityRule).order_by(SecurityRule.id.asc())
    if camera_id is not None:
        stmt = stmt.where(SecurityRule.camera_id == camera_id)
    rows = (await db.scalars(stmt)).all()
    return [
        {
            "id": r.id,
            "camera_id": r.camera_id,
            "zone_id": r.zone_id,
            "name": r.name,
            "rule_type": r.rule_type,
            "target_classes": r.target_classes,
            "min_confidence": r.min_confidence,
            "min_frames_persist": r.min_frames_persist,
            "loiter_seconds": r.loiter_seconds,
            "cooldown_seconds": r.cooldown_seconds,
            "severity": r.severity,
            "schedule": r.schedule,
            "is_enabled": r.is_enabled,
        }
        for r in rows
    ]


@router.post("/api/v1/rules", status_code=status.HTTP_201_CREATED)
async def create_rule(
    body: RuleCreateRequest,
    _: User = Depends(require_role("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    rule = SecurityRule(**body.model_dump())
    db.add(rule)
    await db.commit()
    await _reload_camera_worker(body.camera_id, db)
    return {"id": rule.id, "name": rule.name}


# ---------------------------------------------------------------------------
# Security Events & Evidence
# ---------------------------------------------------------------------------


@router.get("/api/v1/events/stats")
async def get_event_stats(_: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    since_24h = datetime.now(UTC) - timedelta(hours=24)
    total_today = await db.scalar(select(func.count(SecurityEvent.id)).where(SecurityEvent.occurred_at >= since_24h))
    unreviewed = await db.scalar(
        select(func.count(SecurityEvent.id)).where(SecurityEvent.review_status.in_(["unreviewed", "uncertain"]))
    )
    false_positives = await db.scalar(
        select(func.count(SecurityEvent.id)).where(SecurityEvent.review_status == "false_positive")
    )
    return {
        "events_today": total_today or 0,
        "unreviewed_events": unreviewed or 0,
        "false_alarms_reviewed": false_positives or 0,
    }


@router.get("/api/v1/events")
async def list_events(
    camera_id: int | None = None,
    event_type: str | None = None,
    severity: str | None = None,
    review_status: str | None = None,
    search: str | None = None,
    limit: int = Query(default=60, le=300),
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    stmt = (
        select(SecurityEvent)
        .options(selectinload(SecurityEvent.evidence))
        .order_by(SecurityEvent.occurred_at.desc())
        .limit(limit)
    )
    if camera_id is not None:
        stmt = stmt.where(SecurityEvent.camera_id == camera_id)
    if event_type:
        stmt = stmt.where(SecurityEvent.event_type == event_type)
    if severity:
        stmt = stmt.where(SecurityEvent.severity == severity)
    if review_status:
        stmt = stmt.where(SecurityEvent.review_status == review_status)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(
            SecurityEvent.camera_name.ilike(like)
            | SecurityEvent.event_type.ilike(like)
            | SecurityEvent.zone_name.ilike(like)
            | SecurityEvent.notes.ilike(like)
        )

    events = (await db.scalars(stmt)).all()
    return [
        {
            "id": ev.id,
            "event_uid": ev.event_uid,
            "camera_id": ev.camera_id,
            "camera_name": ev.camera_name,
            "zone_name": ev.zone_name,
            "event_type": ev.event_type,
            "severity": ev.severity,
            "confidence": ev.confidence,
            "model_version": ev.model_version,
            "track_id": ev.track_id,
            "duration_seconds": ev.duration_seconds,
            "object_class": ev.object_class,
            "is_uncertain": ev.is_uncertain,
            "alert_status": ev.alert_status,
            "review_status": ev.review_status,
            "notes": ev.notes,
            "occurred_at": ev.occurred_at.isoformat(),
            "evidence": [
                {
                    "id": item.id,
                    "evidence_type": item.evidence_type,
                    "file_size_bytes": item.file_size_bytes,
                    "sha256_hash": item.sha256_hash,
                    "url": f"/api/v1/evidence/{item.id}/file",
                }
                for item in ev.evidence
            ],
        }
        for ev in events
    ]


@router.post("/api/v1/events/{event_id}/review")
async def review_event(
    event_id: int,
    body: EventReviewRequest,
    user: User = Depends(require_role("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ev = await db.get(SecurityEvent, event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Security event not found.")
    ev.review_status = body.classification
    if body.notes:
        ev.notes = body.notes
    db.add(
        EventReview(
            event_id=ev.id,
            reviewer_id=user.id,
            classification=body.classification,
            notes=body.notes,
            added_to_hard_negatives=body.add_to_hard_negatives,
        )
    )
    await db.commit()
    return {"event_id": ev.id, "review_status": ev.review_status}


@router.delete("/api/v1/events/{event_id}")
async def delete_event(
    event_id: int,
    request: Request,
    user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ev = await db.scalar(select(SecurityEvent).options(selectinload(SecurityEvent.evidence)).where(SecurityEvent.id == event_id))
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found.")
    for item in ev.evidence:
        try:
            Path(item.file_path).unlink(missing_ok=True)
        except OSError:
            pass
    await db.delete(ev)
    await write_audit_log(db, user.id, "delete_event", f"event:{event_id}", request)
    return {"deleted": True}


@router.get("/api/v1/evidence/{evidence_id}/file")
async def download_evidence_file(
    evidence_id: int,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    item = await db.get(EventEvidence, evidence_id)
    if not item or not Path(item.file_path).exists():
        raise HTTPException(status_code=404, detail="Evidence file not found.")
    media = "video/mp4" if item.evidence_type == "video_clip" else "image/jpeg"
    return FileResponse(path=item.file_path, media_type=media, filename=Path(item.file_path).name)


@router.post("/api/v1/evidence/retention/run")
async def run_retention(
    _: User = Depends(require_role("admin")),
) -> dict:
    settings = get_settings()
    return enforce_retention_policy(settings.retention_days, settings.max_storage_gb)


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


@router.get("/api/v1/notifications/configs")
async def list_notification_configs(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (await db.scalars(select(NotificationConfig).order_by(NotificationConfig.id.asc()))).all()
    return [
        {
            "id": r.id,
            "channel": r.channel,
            "name": r.name,
            "is_enabled": r.is_enabled,
            "send_snapshots": r.send_snapshots,
            "cooldown_seconds": r.cooldown_seconds,
            "min_severity": r.min_severity,
            "event_types": r.event_types,
            "camera_ids": r.camera_ids,
            "schedule": r.schedule,
            "settings_json": r.settings_json,
            "has_secret": bool(r.secret_ref),
        }
        for r in rows
    ]


@router.post("/api/v1/notifications/configs")
async def upsert_notification_config(
    body: NotificationConfigUpsert,
    _: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cfg = await db.get(NotificationConfig, body.id) if body.id else None
    if not cfg:
        cfg = NotificationConfig(channel=body.channel, name=body.name)
        db.add(cfg)
    cfg.channel = body.channel
    cfg.name = body.name
    cfg.is_enabled = body.is_enabled
    cfg.send_snapshots = body.send_snapshots
    cfg.cooldown_seconds = body.cooldown_seconds
    cfg.min_severity = body.min_severity
    cfg.event_types = body.event_types
    cfg.camera_ids = body.camera_ids
    cfg.schedule = body.schedule
    cfg.settings_json = body.settings_json
    await db.flush()

    if body.secret_token:
        ref = f"notif_{cfg.channel}_{cfg.id}"
        get_credential_store().save_secret(ref, cfg.channel, body.secret_token)
        cfg.secret_ref = ref
    await db.commit()
    return {"id": cfg.id, "channel": cfg.channel, "is_enabled": cfg.is_enabled}


@router.post("/api/v1/notifications/test/{config_id}")
async def test_notification(
    config_id: int,
    _: User = Depends(require_role("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cfg = await db.get(NotificationConfig, config_id)
    if not cfg:
        raise HTTPException(status_code=404, detail="Notification config not found.")

    secret_token = ""
    if cfg.secret_ref:
        sec = get_credential_store().get_secret(cfg.secret_ref)
        secret_token = sec.password if sec else ""

    text = (
        "HIK-AI â€” TEST NOTIFICATION\n\n"
        f"Channel: {cfg.name}\n"
        "Status: Notification delivery test successful."
    )
    res = await notification_dispatcher.dispatch_event_notifications(
        configs=[
            {
                "channel": cfg.channel,
                "is_enabled": True,
                "send_snapshots": False,
                "cooldown_seconds": 0,
                "min_severity": "low",
                "settings_json": cfg.settings_json,
                "secret_token": secret_token,
            }
        ],
        camera_id=0,
        event_type="test_notification",
        severity="critical",
        message_text=text,
    )
    attempt = res[0] if res else None
    return {
        "status": attempt.status if attempt else "failed",
        "latency_ms": attempt.latency_ms if attempt else 0.0,
        "error_message": attempt.error_message if attempt else "Channel could not be dispatched.",
    }


@router.get("/api/v1/notifications/deliveries")
async def list_deliveries(
    limit: int = 50,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (
        await db.scalars(select(NotificationDelivery).order_by(NotificationDelivery.delivered_at.desc()).limit(limit))
    ).all()
    return [
        {
            "id": r.id,
            "event_id": r.event_id,
            "channel": r.channel,
            "recipient": r.recipient,
            "status": r.status,
            "attempts": r.attempts,
            "latency_ms": r.latency_ms,
            "error_message": r.error_message,
            "delivered_at": r.delivered_at.isoformat(),
        }
        for r in rows
    ]
