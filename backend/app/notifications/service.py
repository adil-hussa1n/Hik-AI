"""Notification delivery engine: Telegram Bot API, Windows Toast, MQTT, SMTP, cooldown & retries."""

from __future__ import annotations

import asyncio
import logging
import smtplib
import time
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from app.core.config import get_settings
from app.core.logging_config import redact_sensitive_text

logger = logging.getLogger("hik_ai.notifications")

_SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}


def format_security_alert_message(
    event_type: str,
    camera_name: str,
    zone_name: str | None,
    confidence: float,
    occurred_at: datetime,
    timezone: str = "Asia/Dhaka",
    duration_seconds: float = 0.0,
    status_line: str = "Human presence detected",
) -> str:
    """Format human-readable security alert matching HIK-AI specification."""
    local_time = occurred_at.astimezone(ZoneInfo(timezone)).strftime("%I:%M %p (%d %b)")
    lines = [
        "HIK-AI â€” SECURITY ALERT",
        "",
        f"Event: {event_type.replace('_', ' ').title()}",
        f"Camera: {camera_name}",
        f"Zone: {zone_name or 'Monitored Area'}",
        f"Time: {local_time}",
        f"Confidence: {int(round(confidence * 100))}%",
    ]
    if duration_seconds > 0:
        lines.append(f"Duration: {duration_seconds:.1f}s")
    lines.append(f"Status: {status_line}")
    return "\n".join(lines)


@dataclass(slots=True)
class DeliveryAttemptResult:
    channel: str
    recipient: str
    status: str  # sent, failed, skipped_cooldown
    attempts: int
    latency_ms: float
    error_message: str = ""


class NotificationDispatcher:
    """Delivers multi-channel alerts with per-channel cooldowns and retries."""

    def __init__(self) -> None:
        self._last_sent: dict[tuple[str, int], float] = {}

    def _in_cooldown(self, channel: str, camera_id: int, cooldown_seconds: int) -> bool:
        key = (channel, camera_id)
        last = self._last_sent.get(key)
        if last is not None and (time.monotonic() - last) < cooldown_seconds:
            return True
        return False

    def _mark_sent(self, channel: str, camera_id: int) -> None:
        self._last_sent[(channel, camera_id)] = time.monotonic()

    async def send_telegram(
        self,
        bot_token: str,
        chat_id: str,
        text: str,
        snapshot_path: str | None = None,
        send_snapshot: bool = False,
        max_retries: int = 3,
    ) -> DeliveryAttemptResult:
        if not bot_token or not chat_id:
            return DeliveryAttemptResult("telegram", chat_id or "", "failed", 1, 0.0, "Missing Telegram bot token or chat ID.")

        t0 = time.perf_counter()
        last_err = ""
        for attempt in range(1, max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    if send_snapshot and snapshot_path and Path(snapshot_path).exists():
                        url = f"https://api.telegram.org/bot{bot_token}/sendPhoto"
                        with open(snapshot_path, "rb") as img_f:
                            resp = await client.post(
                                url,
                                data={"chat_id": chat_id, "caption": text[:1024]},
                                files={"photo": ("alert.jpg", img_f, "image/jpeg")},
                            )
                    else:
                        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
                        resp = await client.post(url, json={"chat_id": chat_id, "text": text})

                if resp.status_code == 200 and resp.json().get("ok"):
                    return DeliveryAttemptResult(
                        channel="telegram",
                        recipient=chat_id,
                        status="sent",
                        attempts=attempt,
                        latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                    )
                last_err = redact_sensitive_text(f"HTTP {resp.status_code}: {resp.text[:200]}")
            except Exception as exc:
                last_err = redact_sensitive_text(str(exc))

            if attempt < max_retries:
                await asyncio.sleep(1.5 * attempt)

        return DeliveryAttemptResult(
            channel="telegram",
            recipient=chat_id,
            status="failed",
            attempts=max_retries,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            error_message=last_err,
        )

    def send_windows_toast(self, title: str, message: str) -> DeliveryAttemptResult:
        t0 = time.perf_counter()
        try:
            from winotify import Notification

            toast = Notification(app_id="HIK-AI", title=title, msg=message[:240], duration="short")
            toast.show()
            return DeliveryAttemptResult("windows_toast", "local_desktop", "sent", 1, round((time.perf_counter() - t0) * 1000.0, 2))
        except Exception as exc:
            return DeliveryAttemptResult("windows_toast", "local_desktop", "failed", 1, round((time.perf_counter() - t0) * 1000.0, 2), str(exc))

    def send_mqtt(self, host: str, port: int, topic: str, payload_json: str, username: str = "", password: str = "") -> DeliveryAttemptResult:
        t0 = time.perf_counter()
        try:
            import paho.mqtt.publish as publish

            auth = {"username": username, "password": password} if username else None
            publish.single(topic, payload=payload_json, hostname=host, port=port, auth=auth)
            return DeliveryAttemptResult("mqtt", topic, "sent", 1, round((time.perf_counter() - t0) * 1000.0, 2))
        except Exception as exc:
            return DeliveryAttemptResult("mqtt", topic, "failed", 1, round((time.perf_counter() - t0) * 1000.0, 2), str(exc))

    def send_email(self, host: str, port: int, username: str, password: str, sender: str, recipient: str, subject: str, body: str) -> DeliveryAttemptResult:
        t0 = time.perf_counter()
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = sender
            msg["To"] = recipient
            msg.set_content(body)
            with smtplib.SMTP(host, port, timeout=10) as srv:
                srv.starttls()
                if username:
                    srv.login(username, password)
                srv.send_message(msg)
            return DeliveryAttemptResult("email", recipient, "sent", 1, round((time.perf_counter() - t0) * 1000.0, 2))
        except Exception as exc:
            return DeliveryAttemptResult("email", recipient, "failed", 1, round((time.perf_counter() - t0) * 1000.0, 2), str(exc))

    async def dispatch_event_notifications(
        self,
        configs: list[dict],
        camera_id: int,
        event_type: str,
        severity: str,
        message_text: str,
        snapshot_path: str | None = None,
        mqtt_payload: str = "",
    ) -> list[DeliveryAttemptResult]:
        settings = get_settings()
        results: list[DeliveryAttemptResult] = []
        sev_val = _SEVERITY_RANK.get(severity, 2)

        for cfg in configs:
            if not cfg.get("is_enabled"):
                continue
            min_sev_val = _SEVERITY_RANK.get(cfg.get("min_severity", "medium"), 2)
            if sev_val < min_sev_val:
                continue
            cam_filter = cfg.get("camera_ids") or []
            if cam_filter and camera_id not in cam_filter:
                continue
            type_filter = cfg.get("event_types") or []
            if type_filter and event_type not in type_filter:
                continue

            channel = cfg["channel"]
            cooldown = int(cfg.get("cooldown_seconds", 30))
            # Never silently drop critical intrusion if outside cooldown
            if severity != "critical" and self._in_cooldown(channel, camera_id, cooldown):
                results.append(DeliveryAttemptResult(channel, "", "skipped_cooldown", 0, 0.0))
                continue

            extra = cfg.get("settings_json") or {}
            if channel == "telegram":
                token = cfg.get("secret_token") or settings.telegram_bot_token
                chat_id = extra.get("chat_id") or settings.telegram_chat_id
                res = await self.send_telegram(
                    bot_token=token,
                    chat_id=chat_id,
                    text=message_text,
                    snapshot_path=snapshot_path,
                    send_snapshot=bool(cfg.get("send_snapshots", False)),
                )
            elif channel == "windows_toast":
                res = await asyncio.to_thread(self.send_windows_toast, f"HIK-AI: {event_type}", message_text)
            elif channel == "mqtt" and extra.get("broker_host"):
                topic = f"{extra.get('topic_prefix', 'hik_ai')}/events"
                res = await asyncio.to_thread(
                    self.send_mqtt,
                    extra["broker_host"],
                    int(extra.get("broker_port", 1883)),
                    topic,
                    mqtt_payload or message_text,
                    extra.get("username", ""),
                    cfg.get("secret_token", ""),
                )
            elif channel == "email" and extra.get("smtp_host"):
                res = await asyncio.to_thread(
                    self.send_email,
                    extra["smtp_host"],
                    int(extra.get("smtp_port", 587)),
                    extra.get("username", ""),
                    cfg.get("secret_token", ""),
                    extra.get("from_addr", ""),
                    extra.get("to_addr", ""),
                    f"HIK-AI Alert: {event_type}",
                    message_text,
                )
            else:
                continue

            if res.status == "sent":
                self._mark_sent(channel, camera_id)
            results.append(res)

        return results


notification_dispatcher = NotificationDispatcher()
