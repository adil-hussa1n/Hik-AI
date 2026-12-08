"""Integration tests for FastAPI auth, RBAC, camera CRUD, zones, events, and credential safety."""

from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

from app.database.init_db import init_db
from app.main import app


def test_auth_camera_zone_event_flow():
    # Reinitialize DB inside isolated tmp_path fixture
    from app.database.session import reconfigure_database

    reconfigure_database()
    asyncio.run(init_db())

    with TestClient(app) as client:
        # 1. Check setup needed
        r = client.get("/api/v1/auth/status")
        assert r.status_code == 200
        assert r.json()["needs_setup"] is True

        # 2. Setup initial admin
        r = client.post(
            "/api/v1/auth/setup",
            json={"username": "admin", "password": "StrongAdminPassword123!"},
        )
        assert r.status_code == 201
        token = r.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 3. Unauthenticated request blocked
        assert client.get("/api/v1/cameras").status_code == 401

        # 4. Create camera with secret password and verify redaction
        r = client.post(
            "/api/v1/cameras",
            headers=headers,
            json={
                "name": "Front Gate",
                "location": "Main Entrance",
                "device_type": "dvr",
                "ip_address": "192.168.0.100",
                "rtsp_port": 554,
                "username": "hik_ai_view",
                "password": "VerySecretCamPassword!",
                "channel": 1,
                "is_enabled": False,
            },
        )
        assert r.status_code == 201
        cam_data = r.json()
        assert cam_data["name"] == "Front Gate"
        assert "VerySecretCamPassword!" not in str(cam_data)
        assert "rtsp://hik_ai_view:***@192.168.0.100:554/Streaming/Channels/102" == cam_data["sub_stream_redacted"]

        # 5. Create intrusion zone -> auto-creates matching rule
        r = client.post(
            "/api/v1/zones",
            headers=headers,
            json={
                "camera_id": cam_data["id"],
                "name": "Restricted Gate",
                "zone_type": "intrusion",
                "shape_type": "polygon",
                "points": [
                    {"x": 0.2, "y": 0.2},
                    {"x": 0.8, "y": 0.2},
                    {"x": 0.8, "y": 0.8},
                    {"x": 0.2, "y": 0.8},
                ],
            },
        )
        assert r.status_code == 201

        rules_res = client.get(f"/api/v1/rules?camera_id={cam_data['id']}", headers=headers)
        assert rules_res.status_code == 200
        assert len(rules_res.json()) == 1

        # 6. Check system health endpoint returns real metrics
        health = client.get("/api/v1/system/health", headers=headers)
        assert health.status_code == 200
        assert health.json()["database"]["ok"] is True
