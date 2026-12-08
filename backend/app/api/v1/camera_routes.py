"""Camera discovery, Hikvision configuration, RTSP connection testing, and live MJPEG streaming."""

from __future__ import annotations

import asyncio
import uuid

import av
import cv2
from anyio import CancelScope, to_thread
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.dependencies import get_current_user, require_role, write_audit_log
from app.cameras.credentials import get_credential_store
from app.cameras.discovery import discover_cameras, list_local_ipv4_interfaces
from app.cameras.rtsp import build_hikvision_rtsp_url, build_stream_pair
from app.cameras.tester import test_rtsp_connection
from app.database.models import Camera, CameraHealthRecord, CameraProfile, Device, User
from app.database.session import get_db
from app.rules.false_alarm import apply_privacy_masks
from app.schemas.api import (
    CameraCreateRequest,
    CameraUpdateRequest,
    DiscoveryRequest,
    TestConnectionRequest,
)
from app.streaming.manager import CameraRuntimeConfig, stream_manager

router = APIRouter(tags=["cameras"])


def _serialize_camera(cam: Camera) -> dict:
    worker = stream_manager.get_worker(cam.id)
    rt_state = worker.get_snapshot_state() if worker else None
    return {
        "id": cam.id,
        "device_id": cam.device_id,
        "name": cam.name,
        "location": cam.location,
        "description": cam.description,
        "manufacturer": cam.manufacturer,
        "device_type": cam.device_type,
        "ip_address": cam.ip_address,
        "rtsp_port": cam.rtsp_port,
        "http_port": cam.http_port,
        "channel": cam.channel,
        "transport": cam.transport,
        "main_stream_redacted": cam.main_stream_redacted,
        "sub_stream_redacted": cam.sub_stream_redacted,
        "video_encoding": cam.video_encoding,
        "is_enabled": cam.is_enabled,
        "is_test_source": cam.is_test_source,
        "detection_fps": cam.detection_fps,
        "ai_model_name": cam.ai_model_name,
        "confidence_threshold": cam.confidence_threshold,
        "min_box_area_ratio": cam.min_box_area_ratio,
        "monitoring_schedule": cam.monitoring_schedule,
        "status": rt_state["status"] if rt_state else cam.status,
        "runtime": rt_state,
        "created_at": cam.created_at.isoformat(),
    }


async def build_runtime_config(cam: Camera) -> CameraRuntimeConfig:
    main_stream_url = None
    if cam.is_test_source and cam.test_video_path:
        stream_url = cam.test_video_path
    else:
        secret = get_credential_store().get_secret(cam.credential_ref)
        username = secret.username if secret else ""
        password = secret.password if secret else ""
        pair = build_stream_pair(
            ip_address=cam.ip_address,
            rtsp_port=cam.rtsp_port,
            username=username,
            password=password,
            camera_channel=cam.channel,
            custom_main_path=cam.custom_main_path,
            custom_sub_path=cam.custom_sub_path,
        )
        stream_url = pair.sub_url
        main_stream_url = pair.main_url

    zones = [
        {
            "id": z.id,
            "name": z.name,
            "zone_type": z.zone_type,
            "shape_type": z.shape_type,
            "points": z.points,
            "direction": z.direction,
            "confidence_override": z.confidence_override,
            "priority": z.priority,
            "schedule": z.schedule,
            "is_enabled": z.is_enabled,
        }
        for z in cam.zones
    ]
    rules = [
        {
            "id": r.id,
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
        for r in cam.rules
    ]
    return CameraRuntimeConfig(
        camera_id=cam.id,
        name=cam.name,
        stream_url=stream_url,
        main_stream_url=main_stream_url,
        transport=cam.transport,
        is_test_source=cam.is_test_source,
        detection_fps=cam.detection_fps,
        model_name=cam.ai_model_name,
        confidence_threshold=cam.confidence_threshold,
        min_box_area_ratio=cam.min_box_area_ratio,
        zones=zones,
        rules=rules,
    )


@router.get("/api/v1/discovery/interfaces")
async def get_interfaces(_: User = Depends(get_current_user)) -> list[dict]:
    return [
        {
            "name": i.name,
            "ip_address": i.ip_address,
            "netmask": i.netmask,
            "cidr": i.cidr,
            "is_virtual": i.is_virtual,
        }
        for i in list_local_ipv4_interfaces()
    ]


@router.post("/api/v1/discovery/scan")
async def scan_devices(
    body: DiscoveryRequest,
    _: User = Depends(require_role("admin", "operator")),
) -> dict:
    try:
        return await discover_cameras(body.subnet_cidr)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/api/v1/cameras/test-connection")
async def test_camera_connection(
    body: TestConnectionRequest,
    _: User = Depends(require_role("admin", "operator")),
) -> dict:
    url = build_hikvision_rtsp_url(
        ip_address=body.ip_address,
        rtsp_port=body.rtsp_port,
        username=body.username,
        password=body.password,
        camera_channel=body.channel,
        stream_type=body.stream_type,
        custom_path=body.custom_path,
    )
    res = await asyncio.to_thread(test_rtsp_connection, url, body.transport, 8.0)
    return {
        "success": res.success,
        "redacted_url": res.redacted_url,
        "reachable": res.reachable,
        "rtsp_port_open": res.rtsp_port_open,
        "authenticated": res.authenticated,
        "stream_decoded": res.stream_decoded,
        "error_code": res.error_code,
        "error_message": res.error_message,
        "width": res.width,
        "height": res.height,
        "codec": res.codec,
        "fps": res.fps,
        "connect_latency_ms": res.connect_latency_ms,
        "time_to_first_frame_ms": res.time_to_first_frame_ms,
        "preview_jpeg_base64": res.preview_jpeg_base64,
    }


@router.get("/api/v1/devices")
async def list_devices(_: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> list[dict]:
    devs = (await db.scalars(select(Device).order_by(Device.id.asc()))).all()
    return [
        {
            "id": d.id,
            "name": d.name,
            "manufacturer": d.manufacturer,
            "model": d.model,
            "device_type": d.device_type,
            "ip_address": d.ip_address,
            "rtsp_port": d.rtsp_port,
            "http_port": d.http_port,
        }
        for d in devs
    ]


@router.get("/api/v1/cameras")
async def list_cameras(_: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> list[dict]:
    cams = (
        await db.scalars(
            select(Camera).options(selectinload(Camera.zones), selectinload(Camera.rules)).order_by(Camera.id.asc())
        )
    ).all()
    return [_serialize_camera(c) for c in cams]


@router.post("/api/v1/cameras", status_code=status.HTTP_201_CREATED)
async def create_camera(
    body: CameraCreateRequest,
    request: Request,
    user: User = Depends(require_role("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cred_ref = f"cam_{uuid.uuid4().hex}"
    if not body.is_test_source:
        get_credential_store().save_secret(cred_ref, body.username, body.password)

    pair = build_stream_pair(
        ip_address=body.ip_address,
        rtsp_port=body.rtsp_port,
        username=body.username,
        password=body.password,
        camera_channel=body.channel,
        custom_main_path=body.custom_main_path,
        custom_sub_path=body.custom_sub_path,
    )

    device = await db.scalar(select(Device).where(Device.ip_address == body.ip_address))
    if not device and not body.is_test_source:
        device = Device(
            name=f"{body.manufacturer} ({body.ip_address})",
            manufacturer=body.manufacturer,
            device_type=body.device_type,
            ip_address=body.ip_address,
            rtsp_port=body.rtsp_port,
            http_port=body.http_port,
            credential_ref=cred_ref,
        )
        db.add(device)
        await db.flush()

    cam = Camera(
        device_id=device.id if device else None,
        name=body.name.strip(),
        location=body.location.strip(),
        description=body.description.strip(),
        manufacturer=body.manufacturer,
        device_type=body.device_type,
        ip_address=body.ip_address.strip(),
        rtsp_port=body.rtsp_port,
        http_port=body.http_port,
        channel=body.channel,
        transport=body.transport,
        credential_ref=cred_ref,
        custom_main_path=body.custom_main_path,
        custom_sub_path=body.custom_sub_path,
        main_stream_redacted="test://local_video" if body.is_test_source else pair.main_redacted,
        sub_stream_redacted="test://local_video" if body.is_test_source else pair.sub_redacted,
        video_encoding=body.video_encoding,
        detection_fps=body.detection_fps,
        ai_model_name=body.ai_model_name,
        confidence_threshold=body.confidence_threshold,
        min_box_area_ratio=body.min_box_area_ratio,
        monitoring_schedule=body.monitoring_schedule,
        is_enabled=body.is_enabled,
        is_test_source=body.is_test_source,
        test_video_path=body.test_video_path,
        status="connecting" if body.is_enabled else "disabled",
    )
    db.add(cam)
    await db.flush()
    db.add(CameraProfile(camera_id=cam.id, profile_type="sub", codec=body.video_encoding))
    await write_audit_log(db, user.id, "create_camera", f"camera:{cam.id}", request, {"name": cam.name})
    await db.commit()

    cam_loaded = await db.scalar(
        select(Camera).options(selectinload(Camera.zones), selectinload(Camera.rules)).where(Camera.id == cam.id)
    )
    if cam_loaded and cam_loaded.is_enabled:
        stream_manager.start_camera(await build_runtime_config(cam_loaded))
    return _serialize_camera(cam_loaded or cam)


@router.patch("/api/v1/cameras/{camera_id}")
async def update_camera(
    camera_id: int,
    body: CameraUpdateRequest,
    request: Request,
    user: User = Depends(require_role("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cam = await db.scalar(
        select(Camera).options(selectinload(Camera.zones), selectinload(Camera.rules)).where(Camera.id == camera_id)
    )
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")

    updates = body.model_dump(exclude_unset=True)
    new_user = updates.pop("username", None)
    new_pass = updates.pop("password", None)
    if new_user is not None or new_pass is not None:
        existing = get_credential_store().get_secret(cam.credential_ref)
        u = new_user if new_user is not None else (existing.username if existing else "")
        p = new_pass if new_pass is not None else (existing.password if existing else "")
        get_credential_store().save_secret(cam.credential_ref, u, p)

    for field_name, val in updates.items():
        setattr(cam, field_name, val)

    if not cam.is_test_source:
        secret = get_credential_store().get_secret(cam.credential_ref)
        pair = build_stream_pair(
            ip_address=cam.ip_address,
            rtsp_port=cam.rtsp_port,
            username=secret.username if secret else "",
            password=secret.password if secret else "",
            camera_channel=cam.channel,
            custom_main_path=cam.custom_main_path,
            custom_sub_path=cam.custom_sub_path,
        )
        cam.main_stream_redacted = pair.main_redacted
        cam.sub_stream_redacted = pair.sub_redacted

    await write_audit_log(db, user.id, "update_camera", f"camera:{cam.id}", request)
    await db.commit()

    if cam.is_enabled:
        stream_manager.start_camera(await build_runtime_config(cam))
    else:
        stream_manager.stop_camera(cam.id)
        cam.status = "disabled"
        await db.commit()
    return _serialize_camera(cam)


@router.post("/api/v1/cameras/{camera_id}/restart")
async def restart_camera(
    camera_id: int,
    user: User = Depends(require_role("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cam = await db.scalar(
        select(Camera).options(selectinload(Camera.zones), selectinload(Camera.rules)).where(Camera.id == camera_id)
    )
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    if cam.is_enabled:
        stream_manager.start_camera(await build_runtime_config(cam))
    return {"status": "restarted", "camera_id": camera_id}


@router.delete("/api/v1/cameras/{camera_id}")
async def delete_camera(
    camera_id: int,
    request: Request,
    user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cam = await db.get(Camera, camera_id)
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    stream_manager.stop_camera(camera_id)
    get_credential_store().delete_secret(cam.credential_ref)
    await db.delete(cam)
    await write_audit_log(db, user.id, "delete_camera", f"camera:{camera_id}", request)
    return {"deleted": True, "camera_id": camera_id}


@router.get("/api/v1/cameras/{camera_id}/health")
async def get_camera_health(
    camera_id: int,
    limit: int = 50,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (
        await db.scalars(
            select(CameraHealthRecord)
            .where(CameraHealthRecord.camera_id == camera_id)
            .order_by(CameraHealthRecord.recorded_at.desc())
            .limit(min(limit, 200))
        )
    ).all()
    return [
        {
            "status": r.status,
            "fps_actual": r.fps_actual,
            "inference_latency_ms": r.inference_latency_ms,
            "dropped_frames": r.dropped_frames,
            "reconnect_count": r.reconnect_count,
            "frozen_detected": r.frozen_detected,
            "degradation_score": r.degradation_score,
            "message": r.message,
            "recorded_at": r.recorded_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/api/v1/streams/states")
async def get_stream_states(_: User = Depends(get_current_user)) -> list[dict]:
    return stream_manager.list_states()


@router.get("/api/v1/streams/{camera_id}/snapshot")
async def get_live_snapshot(camera_id: int, _: User = Depends(get_current_user)) -> Response:
    worker = stream_manager.get_worker(camera_id)
    if not worker or not worker.latest_jpeg:
        raise HTTPException(status_code=404, detail="No live frame available yet.")
    return Response(content=worker.latest_jpeg, media_type="image/jpeg")


@router.get("/api/v1/streams/{camera_id}/mjpeg")
async def stream_mjpeg(camera_id: int, _: User = Depends(get_current_user), main: bool = False):
    worker = stream_manager.get_worker(camera_id)
    if not worker:
        raise HTTPException(status_code=404, detail="Camera stream is not running.")

    async def main_frames():
        container = None
        try:
            container = await to_thread.run_sync(
                lambda: av.open(worker.cfg.main_stream_url, options={"rtsp_transport": worker.cfg.transport}, timeout=8)
            )
            frames = container.decode(video=0)

            def next_jpeg():
                frame = next(frames, None)
                if frame is None:
                    return None
                masks = [z for z in worker.cfg.zones if z["zone_type"] == "privacy_mask"]
                image = apply_privacy_masks(frame.to_ndarray(format="bgr24"), masks)
                worker.offer_main_frame(image)
                ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])
                return data.tobytes() if ok else None

            while stream_manager.get_worker(camera_id) is worker:
                jpg = await to_thread.run_sync(next_jpeg)
                if jpg is None or stream_manager.get_worker(camera_id) is not worker:
                    break
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
        except (OSError, ValueError, cv2.error):
            return
        finally:
            if container is not None:
                with CancelScope(shield=True):
                    await to_thread.run_sync(container.close)

    async def frame_generator():
        previous_jpeg = None
        while True:
            w = stream_manager.get_worker(camera_id)
            if not w:
                break
            jpg = w.latest_jpeg
            if jpg and jpg is not previous_jpeg:
                previous_jpeg = jpg
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            await asyncio.sleep(1 / 30)

    if main and not worker.cfg.main_stream_url and not worker.cfg.is_test_source:
        raise HTTPException(status_code=503, detail="Main stream is unavailable.")
    frames = main_frames() if main and worker.cfg.main_stream_url else frame_generator()
    return StreamingResponse(frames, media_type="multipart/x-mixed-replace; boundary=frame")


@router.get("/api/v1/streams/{camera_id}/main/mjpeg")
async def stream_main_mjpeg(camera_id: int, user: User = Depends(get_current_user)):
    return await stream_mjpeg(camera_id, user, main=True)
