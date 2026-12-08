"""Security rule engine: presence, intrusion, line crossing, loitering, schedules, and deduplication."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from app.rules.false_alarm import evaluate_false_alarm_filters, point_in_polygon
from app.tracking.tracker import TrackedObject


def _ccw(ax: float, ay: float, bx: float, by: float, cx: float, cy: float) -> float:
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def check_line_crossing(
    p_prev: tuple[float, float],
    p_curr: tuple[float, float],
    line_a: tuple[float, float],
    line_b: tuple[float, float],
) -> str | None:
    """Return 'a_to_b' or 'b_to_a' if segment p_prev->p_curr crosses directed line A->B, else None."""
    ax, ay = line_a
    bx, by = line_b
    px, py = p_prev
    cx, cy = p_curr

    d1 = _ccw(ax, ay, bx, by, px, py)
    d2 = _ccw(ax, ay, bx, by, cx, cy)
    d3 = _ccw(px, py, cx, cy, ax, ay)
    d4 = _ccw(px, py, cx, cy, bx, by)

    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        # Positive d1 -> negative d2 indicates crossing from left side to right side of A->B
        return "a_to_b" if d1 > 0 else "b_to_a"
    return None


def is_schedule_active(schedule: dict | None, tz_name: str = "Asia/Dhaka", now_dt: datetime | None = None) -> bool:
    """Evaluate monitoring schedule ('always', 'nighttime', 'daytime', or 'custom')."""
    if not schedule:
        return True
    mode = schedule.get("mode", "always")
    if mode == "always":
        return True

    dt = now_dt or datetime.now(ZoneInfo(tz_name))
    hour = dt.hour + dt.minute / 60.0

    if mode == "nighttime":
        return hour >= 18.0 or hour < 6.0
    if mode == "daytime":
        return 6.0 <= hour < 18.0
    if mode == "custom":
        days = schedule.get("days")
        if days and dt.strftime("%a").lower()[:3] not in [d.lower()[:3] for d in days]:
            return False
        start_h = float(schedule.get("start_hour", 0))
        end_h = float(schedule.get("end_hour", 24))
        if start_h <= end_h:
            return start_h <= hour < end_h
        return hour >= start_h or hour < end_h
    return True


@dataclass(slots=True)
class RuleTrigger:
    event_type: str
    severity: str
    zone_id: int | None
    zone_name: str | None
    track_id: str
    object_class: str
    confidence: float
    duration_seconds: float
    is_uncertain: bool
    metadata: dict


class SecurityRuleEvaluator:
    """Evaluates active camera zones and security rules with deduplication cooldowns."""

    def __init__(self, timezone: str = "Asia/Dhaka") -> None:
        self.timezone = timezone
        # Dedupe key: (camera_id, rule_key, track_id) -> last_fired_ts
        self._track_dedupe: dict[tuple[int, str, str], float] = {}
        # Rule cooldown: (camera_id, rule_key) -> last_fired_ts
        self._rule_cooldown: dict[tuple[int, str], float] = {}

    def _can_fire(self, camera_id: int, rule_key: str, track_id: str, cooldown_sec: int, now_ts: float) -> bool:
        t_key = (camera_id, rule_key, track_id)
        if t_key in self._track_dedupe:
            # Never re-fire identical continuous track event within 5 minutes
            if now_ts - self._track_dedupe[t_key] < max(cooldown_sec, 300):
                return False
        r_key = (camera_id, rule_key)
        if r_key in self._rule_cooldown and now_ts - self._rule_cooldown[r_key] < cooldown_sec:
            return False
        self._track_dedupe[t_key] = now_ts
        self._rule_cooldown[r_key] = now_ts
        return True

    def evaluate(
        self,
        camera_id: int,
        tracks: list[TrackedObject],
        zones: list[dict],
        rules: list[dict],
        camera_conf: float,
        min_box_area_ratio: float,
        now_ts: float,
    ) -> list[RuleTrigger]:
        triggers: list[RuleTrigger] = []
        exclusion_zones = [z for z in zones if z.get("zone_type") == "exclusion" and z.get("is_enabled", True)]
        zone_map = {z["id"]: z for z in zones if z.get("id") is not None}

        # If camera has no explicit rules configured, synthesize a sensible default human_presence rule
        effective_rules = rules or [
            {
                "id": 0,
                "name": "Default Human Presence",
                "rule_type": "human_presence",
                "zone_id": None,
                "target_classes": ["person"],
                "min_confidence": camera_conf,
                "min_frames_persist": 5,
                "loiter_seconds": 15.0,
                "cooldown_seconds": 30,
                "severity": "high",
                "schedule": {"mode": "always"},
                "is_enabled": True,
            }
        ]

        for rule in effective_rules:
            if not rule.get("is_enabled", True):
                continue
            if not is_schedule_active(rule.get("schedule"), self.timezone):
                continue

            rule_type = rule["rule_type"]
            target_classes = set(rule.get("target_classes") or ["person"])
            min_conf = float(rule.get("min_confidence") or camera_conf)
            min_frames = int(rule.get("min_frames_persist") or 3)
            cooldown = int(rule.get("cooldown_seconds") or 30)
            zone_id = rule.get("zone_id")
            zone = zone_map.get(zone_id) if zone_id is not None else None
            if zone and zone.get("confidence_override") is not None:
                min_conf = float(zone["confidence_override"])

            for trk in tracks:
                if trk.class_name not in target_classes:
                    continue

                decision = evaluate_false_alarm_filters(
                    track=trk,
                    confidence_threshold=min_conf,
                    min_box_area_ratio=min_box_area_ratio,
                    min_frames_persist=min_frames,
                    exclusion_zones=exclusion_zones,
                )
                if not decision.accepted:
                    continue

                rule_key = f"{rule_type}:{rule.get('id', 0)}:{zone_id or 'all'}"

                if rule_type == "human_presence":
                    if zone and not point_in_polygon(trk.footpoint, zone.get("points") or []):
                        continue
                    if self._can_fire(camera_id, rule_key, trk.track_id, cooldown, now_ts):
                        triggers.append(
                            RuleTrigger(
                                event_type="human_presence" if trk.class_name == "person" else f"{trk.class_name}_detected",
                                severity=rule.get("severity", "medium") if not decision.is_uncertain else "low",
                                zone_id=zone_id,
                                zone_name=zone["name"] if zone else "Monitored Area",
                                track_id=trk.track_id,
                                object_class=trk.class_name,
                                confidence=trk.confidence,
                                duration_seconds=round(trk.age_seconds, 1),
                                is_uncertain=decision.is_uncertain,
                                metadata={"filter_reason": decision.reason},
                            )
                        )

                elif rule_type == "intrusion" and zone:
                    if point_in_polygon(trk.footpoint, zone.get("points") or []):
                        if self._can_fire(camera_id, rule_key, trk.track_id, cooldown, now_ts):
                            triggers.append(
                                RuleTrigger(
                                    event_type="zone_intrusion",
                                    severity="critical" if not decision.is_uncertain else "medium",
                                    zone_id=zone_id,
                                    zone_name=zone["name"],
                                    track_id=trk.track_id,
                                    object_class=trk.class_name,
                                    confidence=trk.confidence,
                                    duration_seconds=round(trk.age_seconds, 1),
                                    is_uncertain=decision.is_uncertain,
                                    metadata={"filter_reason": decision.reason},
                                )
                            )

                elif rule_type == "line_crossing" and zone:
                    pts = zone.get("points") or []
                    if len(pts) >= 2 and len(trk.centroid_history) >= 2:
                        p_prev = trk.centroid_history[-2]
                        p_curr = trk.centroid_history[-1]
                        direction = check_line_crossing(
                            p_prev,
                            p_curr,
                            (pts[0]["x"], pts[0]["y"]),
                            (pts[1]["x"], pts[1]["y"]),
                        )
                        allowed_dir = zone.get("direction", "both")
                        if direction and (allowed_dir == "both" or allowed_dir == direction):
                            if self._can_fire(camera_id, rule_key, trk.track_id, cooldown, now_ts):
                                triggers.append(
                                    RuleTrigger(
                                        event_type="line_crossing",
                                        severity=rule.get("severity", "high"),
                                        zone_id=zone_id,
                                        zone_name=zone["name"],
                                        track_id=trk.track_id,
                                        object_class=trk.class_name,
                                        confidence=trk.confidence,
                                        duration_seconds=round(trk.age_seconds, 1),
                                        is_uncertain=decision.is_uncertain,
                                        metadata={"direction": direction, "filter_reason": decision.reason},
                                    )
                                )

                elif rule_type == "loitering" and zone:
                    inside = point_in_polygon(trk.footpoint, zone.get("points") or [])
                    if inside:
                        enter_ts = trk.zone_enter_ts.setdefault(zone["id"], now_ts)
                        dwell = now_ts - enter_ts
                        if dwell >= float(rule.get("loiter_seconds", 15.0)):
                            if self._can_fire(camera_id, rule_key, trk.track_id, cooldown, now_ts):
                                triggers.append(
                                    RuleTrigger(
                                        event_type="loitering",
                                        severity=rule.get("severity", "high"),
                                        zone_id=zone_id,
                                        zone_name=zone["name"],
                                        track_id=trk.track_id,
                                        object_class=trk.class_name,
                                        confidence=trk.confidence,
                                        duration_seconds=round(dwell, 1),
                                        is_uncertain=decision.is_uncertain,
                                        metadata={"dwell_seconds": round(dwell, 1)},
                                    )
                                )
                    else:
                        trk.zone_enter_ts.pop(zone["id"], None)

        # Objective threat & safety heuristics: sharp/blunt objects, unattended bags, person fall, rapid approach, altercation
        person_tracks = [t for t in tracks if t.class_name == "person" and t.hits >= 3 and t.confidence >= camera_conf]
        for trk in tracks:
            if trk.class_name in {"knife", "baseball_bat", "scissors"} and trk.hits >= 2 and trk.confidence >= max(0.42, camera_conf):
                if self._can_fire(camera_id, f"threat:{trk.class_name}", trk.track_id, 30, now_ts):
                    triggers.append(
                        RuleTrigger(
                            event_type="weapon_detected",
                            severity="critical",
                            zone_id=None,
                            zone_name="Monitored Area",
                            track_id=trk.track_id,
                            object_class=trk.class_name,
                            confidence=trk.confidence,
                            duration_seconds=round(trk.age_seconds, 1),
                            is_uncertain=False,
                            metadata={"note": f"{trk.class_name} detected; verify immediately"},
                        )
                    )
            elif trk.class_name in {"backpack", "handbag", "suitcase"} and trk.hits >= 4 and trk.age_seconds >= 20.0:
                if self._can_fire(camera_id, "safety:unattended_object", trk.track_id, 60, now_ts):
                    triggers.append(
                        RuleTrigger(
                            event_type="unattended_object",
                            severity="medium",
                            zone_id=None,
                            zone_name="Monitored Area",
                            track_id=trk.track_id,
                            object_class=trk.class_name,
                            confidence=trk.confidence,
                            duration_seconds=round(trk.age_seconds, 1),
                            is_uncertain=False,
                            metadata={"note": f"Unattended {trk.class_name} stationary for {trk.age_seconds:.0f}s"},
                        )
                    )

        for trk in person_tracks:
            x1, y1, x2, y2 = trk.bbox_xyxy
            bw, bh = max(1e-4, x2 - x1), max(1e-4, y2 - y1)
            if trk.hits >= 4 and (bw / bh) >= 1.35 and y2 >= 0.45:
                if self._can_fire(camera_id, "safety:person_fall", trk.track_id, 45, now_ts):
                    triggers.append(
                        RuleTrigger(
                            event_type="person_fall",
                            severity="high",
                            zone_id=None,
                            zone_name="Monitored Area",
                            track_id=trk.track_id,
                            object_class="person",
                            confidence=trk.confidence,
                            duration_seconds=round(trk.age_seconds, 1),
                            is_uncertain=False,
                            metadata={"aspect_ratio": round(bw / bh, 2)},
                        )
                    )

        fast_persons: list[TrackedObject] = []
        for trk in person_tracks:
            if len(trk.centroid_history) >= 3:
                p0 = trk.centroid_history[-3]
                p2 = trk.centroid_history[-1]
                disp = ((p2[0] - p0[0]) ** 2 + (p2[1] - p0[1]) ** 2) ** 0.5
                if disp >= 0.14:
                    fast_persons.append(trk)
                    if self._can_fire(camera_id, "threat:rapid_approach", trk.track_id, 30, now_ts):
                        triggers.append(
                            RuleTrigger(
                                event_type="rapid_approach",
                                severity="high",
                                zone_id=None,
                                zone_name="Monitored Area",
                                track_id=trk.track_id,
                                object_class="person",
                                confidence=trk.confidence,
                                duration_seconds=round(trk.age_seconds, 1),
                                is_uncertain=False,
                                metadata={"displacement": round(disp, 3)},
                            )
                        )

        if len(fast_persons) >= 2:
            for i in range(len(fast_persons)):
                for j in range(i + 1, len(fast_persons)):
                    a, b = fast_persons[i].bbox_xyxy, fast_persons[j].bbox_xyxy
                    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
                    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
                    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
                    if inter > 0.0:
                        pair_key = f"{fast_persons[i].track_id}_{fast_persons[j].track_id}"
                        if self._can_fire(camera_id, "threat:altercation", pair_key, 30, now_ts):
                            triggers.append(
                                RuleTrigger(
                                    event_type="potential_altercation",
                                    severity="critical",
                                    zone_id=None,
                                    zone_name="Monitored Area",
                                    track_id=pair_key,
                                    object_class="person",
                                    confidence=min(fast_persons[i].confidence, fast_persons[j].confidence),
                                    duration_seconds=round(fast_persons[i].age_seconds, 1),
                                    is_uncertain=False,
                                    metadata={"note": "Rapid multi-person close-proximity motion detected"},
                                )
                            )

        return triggers
