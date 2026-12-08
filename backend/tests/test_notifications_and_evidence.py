"""Tests for evidence snapshots, SHA-256 integrity hashes, MP4 clips, and notification formatting."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from app.evidence.recorder import (
    compute_sha256,
    enforce_retention_policy,
    save_event_snapshots,
    write_mp4_clip,
)
from app.notifications.service import format_security_alert_message, notification_dispatcher


def test_snapshot_and_mp4_clip_evidence(tmp_path: Path):
    frame = np.full((240, 320, 3), 120, dtype=np.uint8)
    tracks = [
        {
            "track_id": "T-1",
            "class_name": "person",
            "confidence": 0.94,
            "bbox_xyxy": [0.2, 0.2, 0.5, 0.8],
        }
    ]
    zones = [
        {
            "id": 1,
            "zone_type": "intrusion",
            "is_enabled": True,
            "points": [{"x": 0.1, "y": 0.1}, {"x": 0.9, "y": 0.1}, {"x": 0.9, "y": 0.9}, {"x": 0.1, "y": 0.9}],
        },
        {
            "id": 2,
            "zone_type": "privacy_mask",
            "is_enabled": True,
            "points": [{"x": 0.0, "y": 0.0}, {"x": 0.1, "y": 0.0}, {"x": 0.1, "y": 0.1}, {"x": 0.0, "y": 0.1}],
        },
    ]

    snaps = save_event_snapshots("evt_test_001", 1, "Front Gate", frame, tracks, zones)
    assert len(snaps) == 2
    for s in snaps:
        p = Path(s.file_path)
        assert p.exists()
        assert s.file_size_bytes > 0
        assert len(s.sha256_hash) == 64
        assert compute_sha256(p) == s.sha256_hash

    clip = write_mp4_clip("evt_test_001", 1, [frame, frame, frame], fps=6.0)
    assert clip is not None
    assert Path(clip.file_path).exists()
    assert clip.file_size_bytes > 0

    ret = enforce_retention_policy(retention_days=30, max_storage_gb=50.0)
    assert ret["deleted_files"] == 0


def test_notification_formatting_and_cooldown():
    dt = datetime(2026, 12, 7, 20, 35, tzinfo=UTC)
    msg = format_security_alert_message(
        event_type="human_presence",
        camera_name="Front Gate",
        zone_name="Restricted Entrance",
        confidence=0.94,
        occurred_at=dt,
        timezone="Asia/Dhaka",
    )
    assert "HIK-AI â€” SECURITY ALERT" in msg
    assert "Camera: Front Gate" in msg
    assert "Zone: Restricted Entrance" in msg
    assert "Confidence: 94%" in msg

    notification_dispatcher._mark_sent("telegram", 99)
    assert notification_dispatcher._in_cooldown("telegram", 99, 30)
