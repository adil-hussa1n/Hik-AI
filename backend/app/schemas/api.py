"""Pydantic request and response schemas for HIK-AI v1 REST API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class SetupAdminRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8, max_length=128)
    email: str | None = None


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: int
    username: str
    email: str | None
    role: str
    is_active: bool
    last_login_at: datetime | None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserOut


class DiscoveryRequest(BaseModel):
    subnet_cidr: str | None = Field(default=None, description="Optional private IPv4 CIDR e.g. 192.168.0.0/24")


class TestConnectionRequest(BaseModel):
    ip_address: str = Field(min_length=1, max_length=128)
    rtsp_port: int = Field(default=554, ge=1, le=65535)
    username: str = Field(default="", max_length=128)
    password: str = Field(default="", max_length=128)
    channel: int = Field(default=1, ge=1, le=256)
    stream_type: Literal["main", "sub"] = "sub"
    custom_path: str | None = None
    transport: Literal["tcp", "udp"] = "tcp"


class CameraCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    location: str = ""
    description: str = ""
    manufacturer: str = "Hikvision"
    device_type: Literal["dvr", "nvr", "ip_camera"] = "dvr"
    ip_address: str = Field(min_length=1, max_length=128)
    rtsp_port: int = Field(default=554, ge=1, le=65535)
    http_port: int = Field(default=80, ge=1, le=65535)
    username: str = ""
    password: str = ""
    channel: int = Field(default=1, ge=1, le=256)
    transport: Literal["tcp", "udp"] = "tcp"
    custom_main_path: str | None = None
    custom_sub_path: str | None = None
    video_encoding: str = "h264"
    detection_fps: float = Field(default=4.0, ge=0.5, le=15.0)
    ai_model_name: str = "yolo26s"
    confidence_threshold: float = Field(default=0.40, ge=0.1, le=0.95)
    min_box_area_ratio: float = Field(default=0.0008, ge=0.0001, le=0.2)
    monitoring_schedule: dict = Field(default_factory=lambda: {"mode": "always"})
    is_enabled: bool = True
    is_test_source: bool = False
    test_video_path: str | None = None


class CameraUpdateRequest(BaseModel):
    name: str | None = None
    location: str | None = None
    description: str | None = None
    ip_address: str | None = None
    rtsp_port: int | None = None
    http_port: int | None = None
    channel: int | None = None
    transport: Literal["tcp", "udp"] | None = None
    username: str | None = None
    password: str | None = None
    custom_main_path: str | None = None
    custom_sub_path: str | None = None
    detection_fps: float | None = Field(default=None, ge=0.5, le=15.0)
    ai_model_name: str | None = None
    confidence_threshold: float | None = Field(default=None, ge=0.1, le=0.95)
    min_box_area_ratio: float | None = None
    monitoring_schedule: dict | None = None
    is_enabled: bool | None = None


class PointNorm(BaseModel):
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)


class ZoneCreateRequest(BaseModel):
    camera_id: int
    name: str = Field(min_length=1, max_length=120)
    zone_type: Literal["intrusion", "line", "exclusion", "privacy_mask", "presence"] = "intrusion"
    shape_type: Literal["polygon", "rectangle", "line"] = "polygon"
    points: list[PointNorm] = Field(min_length=2)
    direction: Literal["a_to_b", "b_to_a", "both"] = "both"
    confidence_override: float | None = Field(default=None, ge=0.1, le=0.95)
    priority: Literal["low", "medium", "high", "critical"] = "high"
    schedule: dict = Field(default_factory=lambda: {"mode": "always"})
    is_enabled: bool = True
    color: str = "#ef4444"


class RuleCreateRequest(BaseModel):
    camera_id: int
    zone_id: int | None = None
    name: str = Field(min_length=1, max_length=120)
    rule_type: Literal["human_presence", "intrusion", "line_crossing", "loitering", "camera_health"]
    target_classes: list[str] = Field(default_factory=lambda: ["person"])
    min_confidence: float = Field(default=0.40, ge=0.1, le=0.95)
    min_frames_persist: int = Field(default=3, ge=1, le=30)
    loiter_seconds: float = Field(default=15.0, ge=2.0, le=600.0)
    cooldown_seconds: int = Field(default=30, ge=5, le=3600)
    severity: Literal["low", "medium", "high", "critical"] = "high"
    schedule: dict = Field(default_factory=lambda: {"mode": "always"})
    is_enabled: bool = True


class EventReviewRequest(BaseModel):
    classification: Literal["correct_detection", "false_positive", "uncertain", "needs_further_review"]
    notes: str = ""
    add_to_hard_negatives: bool = False


class NotificationConfigUpsert(BaseModel):
    id: int | None = None
    channel: Literal["telegram", "web_push", "windows_toast", "email", "mqtt"]
    name: str = Field(min_length=1, max_length=120)
    is_enabled: bool = False
    send_snapshots: bool = False
    cooldown_seconds: int = Field(default=30, ge=5, le=3600)
    min_severity: Literal["low", "medium", "high", "critical"] = "medium"
    event_types: list[str] = Field(default_factory=list)
    camera_ids: list[int] = Field(default_factory=list)
    schedule: dict = Field(default_factory=lambda: {"mode": "always"})
    settings_json: dict = Field(default_factory=dict)
    secret_token: str | None = None


class ModelSwitchRequest(BaseModel):
    model_name: str
    backend: Literal["openvino", "onnx", "pytorch"] = "openvino"
    device: str = "AUTO"
    imgsz: int = Field(default=640, ge=320, le=1280)


class BenchmarkRunRequest(BaseModel):
    model_name: str = "yolo26s"
    backend: Literal["openvino", "onnx", "pytorch"] = "openvino"
    device: str = "AUTO"
    imgsz: int = Field(default=640, ge=320, le=1280)
    sample_count: int = Field(default=20, ge=5, le=100)


class DatasetCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    source_type: Literal["cctv_local", "coco", "nightowls", "exdark", "widerperson"] = "cctv_local"
    description: str = ""
    class_names: list[str] = Field(default_factory=lambda: ["person", "car", "motorcycle", "bicycle", "cat", "dog", "bird"])


class ExtractVideoRequest(BaseModel):
    video_path: str
    interval_seconds: float = Field(default=2.0, ge=0.2, le=60.0)
    dedup_hamming_threshold: int = Field(default=5, ge=0, le=20)
    max_frames: int = Field(default=200, ge=1, le=2000)
    session_id: str | None = None
    scenario_tag: str = "general"


class AnnotationItem(BaseModel):
    class_id: int
    class_name: str
    x_center: float = Field(ge=0.0, le=1.0)
    y_center: float = Field(ge=0.0, le=1.0)
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)


class SaveAnnotationsRequest(BaseModel):
    is_negative: bool = False
    reviewed: bool = True
    annotations: list[AnnotationItem] = Field(default_factory=list)
