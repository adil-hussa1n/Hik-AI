"""Tests for within-camera ByteTrack tracking, false-alarm filters, zones, line crossing, and loitering."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np

from app.inference.engine import RawDetection
from app.rules.engine import SecurityRuleEvaluator, check_line_crossing, is_schedule_active
from app.rules.false_alarm import (
    apply_privacy_masks,
    evaluate_false_alarm_filters,
    point_in_polygon,
)
from app.tracking.tracker import CameraTracker


def _det(cls_name: str, conf: float, box: tuple[float, float, float, float]) -> RawDetection:
    return RawDetection(
        class_id=0 if cls_name == "person" else 14,
        class_name=cls_name,
        confidence=conf,
        bbox_xyxy=box,
        bbox_px=(0, 0, 100, 100),
    )


def test_repeated_weak_motorcycle_starts_a_track():
    tracker = CameraTracker()
    bike = _det("motorcycle", 0.28, (0.75, 0.3, 0.83, 0.5))
    assert tracker.update([bike]) == []
    assert tracker.update([]) == []
    assert tracker.update([bike]) == []
    track, = tracker.update([bike])
    assert track.class_name == "motorcycle"
    assert tracker.update([bike])[0].track_id == track.track_id


def test_tracker_persistence_and_insect_flash_rejection():
    tracker = CameraTracker(high_conf_thresh=0.35, low_conf_thresh=0.18)
    # Single-frame spike (e.g., mosquito flash)
    t1 = tracker.update([_det("person", 0.55, (0.4, 0.4, 0.5, 0.7))], now_ts=1.0)
    assert len(t1) == 1
    decision1 = evaluate_false_alarm_filters(t1[0], 0.40, 0.0008, 3, [])
    assert not decision1.accepted
    assert decision1.reason == "awaiting_temporal_persistence"

    # Second & third consecutive frames confirm real person track
    tracker.update([_det("person", 0.58, (0.41, 0.4, 0.51, 0.7))], now_ts=1.3)
    t3 = tracker.update([_det("person", 0.62, (0.42, 0.4, 0.52, 0.7))], now_ts=1.6)
    assert t3[0].track_id == t1[0].track_id
    decision3 = evaluate_false_alarm_filters(t3[0], 0.40, 0.0008, 3, [])
    assert decision3.accepted
    assert not decision3.is_uncertain


def test_lens_obstruction_oversized_rejected():
    tracker = CameraTracker()
    for i in range(4):
        trks = tracker.update([_det("person", 0.80, (0.01, 0.01, 0.99, 0.99))], now_ts=float(i))
    decision = evaluate_false_alarm_filters(trks[0], 0.40, 0.0008, 3, [])
    assert not decision.accepted
    assert decision.reason == "lens_obstruction_oversized"


def test_uncertain_low_light_person_preserved_for_review():
    tracker = CameraTracker(high_conf_thresh=0.30, low_conf_thresh=0.18)
    for i in range(4):
        trks = tracker.update([_det("person", 0.32, (0.2, 0.2, 0.3, 0.5))], now_ts=float(i))
    decision = evaluate_false_alarm_filters(trks[0], 0.40, 0.0008, 3, [])
    assert decision.accepted
    assert decision.is_uncertain


def test_exclusion_zone_and_privacy_mask():
    poly = [{"x": 0.0, "y": 0.0}, {"x": 0.5, "y": 0.0}, {"x": 0.5, "y": 0.5}, {"x": 0.0, "y": 0.5}]
    assert point_in_polygon((0.25, 0.25), poly)
    assert not point_in_polygon((0.75, 0.75), poly)

    frame = np.full((100, 100, 3), 255, dtype=np.uint8)
    masked = apply_privacy_masks(frame, [{"is_enabled": True, "points": poly}])
    assert masked[10, 10].sum() == 0
    assert masked[80, 80].sum() == 255 * 3


def test_line_crossing_directions():
    # Vertical line at x=0.5 from y=0 to y=1
    a = (0.5, 0.0)
    b = (0.5, 1.0)
    assert check_line_crossing((0.3, 0.5), (0.7, 0.5), a, b) == "a_to_b"
    assert check_line_crossing((0.7, 0.5), (0.3, 0.5), a, b) == "b_to_a"
    assert check_line_crossing((0.2, 0.5), (0.4, 0.5), a, b) is None


def test_intrusion_loitering_and_deduplication():
    tracker = CameraTracker()
    evaluator = SecurityRuleEvaluator()
    zone = {
        "id": 10,
        "name": "Front Gate",
        "zone_type": "intrusion",
        "points": [{"x": 0.3, "y": 0.3}, {"x": 0.8, "y": 0.3}, {"x": 0.8, "y": 0.9}, {"x": 0.3, "y": 0.9}],
        "is_enabled": True,
    }
    rules = [
        {
            "id": 1,
            "zone_id": 10,
            "name": "Gate Intrusion",
            "rule_type": "intrusion",
            "target_classes": ["person"],
            "min_confidence": 0.40,
            "min_frames_persist": 3,
            "cooldown_seconds": 30,
            "severity": "critical",
            "is_enabled": True,
        },
        {
            "id": 2,
            "zone_id": 10,
            "name": "Gate Loitering",
            "rule_type": "loitering",
            "target_classes": ["person"],
            "min_confidence": 0.40,
            "min_frames_persist": 3,
            "loiter_seconds": 10.0,
            "cooldown_seconds": 30,
            "severity": "high",
            "is_enabled": True,
        },
    ]

    triggers_all = []
    for t in [1.0, 2.0, 3.0, 14.0]:
        trks = tracker.update([_det("person", 0.92, (0.45, 0.4, 0.65, 0.8))], now_ts=t)
        trigs = evaluator.evaluate(1, trks, [zone], rules, 0.40, 0.0008, now_ts=t)
        triggers_all.extend(trigs)

    types = [tr.event_type for tr in triggers_all]
    assert types.count("zone_intrusion") == 1  # Deduplicated for same track
    assert types.count("loitering") == 1


def test_nighttime_schedule_asia_dhaka():
    tz = ZoneInfo("Asia/Dhaka")
    night_dt = datetime(2026, 12, 7, 23, 30, tzinfo=tz)
    day_dt = datetime(2026, 12, 7, 13, 0, tzinfo=tz)
    assert is_schedule_active({"mode": "nighttime"}, "Asia/Dhaka", night_dt)
    assert not is_schedule_active({"mode": "nighttime"}, "Asia/Dhaka", day_dt)


def test_weapon_and_rapid_approach_threat_detection():
    tracker = CameraTracker()
    evaluator = SecurityRuleEvaluator()
    knife_det = RawDetection(
        class_id=43,
        class_name="knife",
        confidence=0.72,
        bbox_xyxy=(0.4, 0.4, 0.46, 0.52),
        bbox_px=(0, 0, 50, 50),
    )
    triggers_all = []
    for idx, x in enumerate([0.1, 0.18, 0.26, 0.34]):
        trks = tracker.update(
            [_det("person", 0.88, (x, 0.3, x + 0.18, 0.7)), knife_det],
            now_ts=float(idx + 1),
        )
        triggers_all.extend(evaluator.evaluate(1, trks, [], [], 0.40, 0.0008, now_ts=float(idx + 1)))

    types = {t.event_type for t in triggers_all}
    assert "weapon_detected" in types
    assert "rapid_approach" in types


def test_person_fall_and_unattended_object():
    tracker = CameraTracker()
    evaluator = SecurityRuleEvaluator()
    bag_det = RawDetection(
        class_id=24,
        class_name="backpack",
        confidence=0.80,
        bbox_xyxy=(0.2, 0.5, 0.3, 0.65),
        bbox_px=(0, 0, 50, 50),
    )
    triggers_all = []
    for ts in [0.0, 5.0, 10.0, 22.0]:
        trks = tracker.update(
            [_det("person", 0.85, (0.4, 0.55, 0.72, 0.75)), bag_det],
            now_ts=ts,
        )
        triggers_all.extend(evaluator.evaluate(1, trks, [], [], 0.40, 0.0008, now_ts=ts))

    types = {t.event_type for t in triggers_all}
    assert "person_fall" in types
    assert "unattended_object" in types


def test_fire_smoke_heuristic():
    from app.rules.false_alarm import detect_fire_smoke_heuristic

    dark = np.zeros((180, 320, 3), dtype=np.uint8)
    _, _, g0 = detect_fire_smoke_heuristic(dark, None)
    flame = dark.copy()
    flame[40:100, 100:180] = (0, 110, 255)  # Bright orange/red BGR
    fire, smoke, _ = detect_fire_smoke_heuristic(flame, g0)
    assert fire is True
    assert smoke is False
