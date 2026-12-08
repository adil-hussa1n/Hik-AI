"""Normalized SQLAlchemy ORM schema for HIK-AI.

Compatible with SQLite (WAL mode) and PostgreSQL migrations.
Never stores plaintext camera passwords or tokens.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------
# Auth & RBAC
# ---------------------------------------------------------------------------


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(255), default="")
    permissions: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    users: Mapped[list[User]] = relationship(back_populates="role")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    role: Mapped[Role] = relationship(back_populates="users")
    audit_logs: Mapped[list[AuditLog]] = relationship(back_populates="user")


# ---------------------------------------------------------------------------
# Devices, Cameras, Profiles & Health
# ---------------------------------------------------------------------------


class Device(Base):
    """Physical DVR, NVR, or standalone IP camera host."""

    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    manufacturer: Mapped[str] = mapped_column(String(64), default="Hikvision")
    model: Mapped[str] = mapped_column(String(120), default="Unknown")
    device_type: Mapped[str] = mapped_column(String(32), default="dvr")  # dvr, nvr, ip_camera
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    rtsp_port: Mapped[int] = mapped_column(Integer, default=554)
    http_port: Mapped[int] = mapped_column(Integer, default=80)
    credential_ref: Mapped[str] = mapped_column(String(128), default="")
    discovery_method: Mapped[str] = mapped_column(String(32), default="manual")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    cameras: Mapped[list[Camera]] = relationship(back_populates="device", cascade="all, delete-orphan")


class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    location: Mapped[str] = mapped_column(String(120), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    manufacturer: Mapped[str] = mapped_column(String(64), default="Hikvision")
    device_type: Mapped[str] = mapped_column(String(32), default="dvr")
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False)
    rtsp_port: Mapped[int] = mapped_column(Integer, default=554)
    http_port: Mapped[int] = mapped_column(Integer, default=80)
    channel: Mapped[int] = mapped_column(Integer, default=1)
    transport: Mapped[str] = mapped_column(String(8), default="tcp")
    credential_ref: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    custom_main_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    custom_sub_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Redacted display URLs only (no password)
    main_stream_redacted: Mapped[str] = mapped_column(String(255), default="")
    sub_stream_redacted: Mapped[str] = mapped_column(String(255), default="")
    video_encoding: Mapped[str] = mapped_column(String(32), default="h264")
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    is_test_source: Mapped[bool] = mapped_column(Boolean, default=False)
    test_video_path: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Per-camera AI & schedule settings
    detection_fps: Mapped[float] = mapped_column(Float, default=4.0)
    ai_model_name: Mapped[str] = mapped_column(String(64), default="yolo26s")
    confidence_threshold: Mapped[float] = mapped_column(Float, default=0.40)
    min_box_area_ratio: Mapped[float] = mapped_column(Float, default=0.0008)
    monitoring_schedule: Mapped[dict] = mapped_column(JSON, default=lambda: {"mode": "always"})
    status: Mapped[str] = mapped_column(String(32), default="offline")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    device: Mapped[Device | None] = relationship(back_populates="cameras")
    profiles: Mapped[list[CameraProfile]] = relationship(back_populates="camera", cascade="all, delete-orphan")
    health_records: Mapped[list[CameraHealthRecord]] = relationship(back_populates="camera", cascade="all, delete-orphan")
    zones: Mapped[list[DetectionZone]] = relationship(back_populates="camera", cascade="all, delete-orphan")
    rules: Mapped[list[SecurityRule]] = relationship(back_populates="camera", cascade="all, delete-orphan")
    events: Mapped[list[SecurityEvent]] = relationship(back_populates="camera", cascade="all, delete-orphan")


class CameraProfile(Base):
    __tablename__ = "camera_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True)
    profile_type: Mapped[str] = mapped_column(String(16), default="sub")  # main, sub
    codec: Mapped[str] = mapped_column(String(32), default="h264")
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    fps: Mapped[float] = mapped_column(Float, default=0.0)
    bitrate_kbps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    camera: Mapped[Camera] = relationship(back_populates="profiles")


class CameraHealthRecord(Base):
    __tablename__ = "camera_health_records"
    __table_args__ = (Index("ix_cam_health_cam_time", "camera_id", "recorded_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    fps_actual: Mapped[float] = mapped_column(Float, default=0.0)
    inference_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    dropped_frames: Mapped[int] = mapped_column(Integer, default=0)
    reconnect_count: Mapped[int] = mapped_column(Integer, default=0)
    frozen_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    degradation_score: Mapped[float] = mapped_column(Float, default=0.0)
    message: Mapped[str] = mapped_column(String(255), default="")
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    camera: Mapped[Camera] = relationship(back_populates="health_records")


# ---------------------------------------------------------------------------
# Zones & Rules
# ---------------------------------------------------------------------------


class DetectionZone(Base):
    __tablename__ = "detection_zones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    zone_type: Mapped[str] = mapped_column(String(32), default="intrusion")  # intrusion, line, exclusion, privacy_mask, presence
    shape_type: Mapped[str] = mapped_column(String(32), default="polygon")  # polygon, rectangle, line
    # Normalized [0..1] coordinates: [{"x": 0.1, "y": 0.2}, ...]
    points: Mapped[list] = mapped_column(JSON, nullable=False)
    direction: Mapped[str] = mapped_column(String(16), default="both")  # a_to_b, b_to_a, both
    confidence_override: Mapped[float | None] = mapped_column(Float, nullable=True)
    priority: Mapped[str] = mapped_column(String(16), default="high")  # low, medium, high, critical
    schedule: Mapped[dict] = mapped_column(JSON, default=lambda: {"mode": "always"})
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    color: Mapped[str] = mapped_column(String(16), default="#ef4444")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    camera: Mapped[Camera] = relationship(back_populates="zones")
    rules: Mapped[list[SecurityRule]] = relationship(back_populates="zone", cascade="all, delete-orphan")


class SecurityRule(Base):
    __tablename__ = "security_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True)
    zone_id: Mapped[int | None] = mapped_column(ForeignKey("detection_zones.id", ondelete="CASCADE"), nullable=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(32), nullable=False)  # human_presence, intrusion, line_crossing, loitering, camera_health
    target_classes: Mapped[list] = mapped_column(JSON, default=lambda: ["person"])
    min_confidence: Mapped[float] = mapped_column(Float, default=0.40)
    min_frames_persist: Mapped[int] = mapped_column(Integer, default=3)
    loiter_seconds: Mapped[float] = mapped_column(Float, default=15.0)
    cooldown_seconds: Mapped[int] = mapped_column(Integer, default=30)
    severity: Mapped[str] = mapped_column(String(16), default="high")
    schedule: Mapped[dict] = mapped_column(JSON, default=lambda: {"mode": "always"})
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    camera: Mapped[Camera] = relationship(back_populates="rules")
    zone: Mapped[DetectionZone | None] = relationship(back_populates="rules")


# ---------------------------------------------------------------------------
# Security Events, Evidence & Reviews
# ---------------------------------------------------------------------------


class SecurityEvent(Base):
    __tablename__ = "security_events"
    __table_args__ = (
        Index("ix_events_camera_time", "camera_id", "occurred_at"),
        Index("ix_events_type_severity", "event_type", "severity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_uid: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    camera_id: Mapped[int] = mapped_column(ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False)
    camera_name: Mapped[str] = mapped_column(String(120), nullable=False)
    zone_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="medium")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    model_version: Mapped[str] = mapped_column(String(64), default="")
    track_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    object_class: Mapped[str] = mapped_column(String(32), default="person")
    is_uncertain: Mapped[bool] = mapped_column(Boolean, default=False)
    alert_status: Mapped[str] = mapped_column(String(32), default="pending")
    review_status: Mapped[str] = mapped_column(String(32), default="unreviewed")
    notes: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    camera: Mapped[Camera] = relationship(back_populates="events")
    evidence: Mapped[list[EventEvidence]] = relationship(back_populates="event", cascade="all, delete-orphan")
    reviews: Mapped[list[EventReview]] = relationship(back_populates="event", cascade="all, delete-orphan")
    deliveries: Mapped[list[NotificationDelivery]] = relationship(back_populates="event", cascade="all, delete-orphan")


class EventEvidence(Base):
    __tablename__ = "event_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("security_events.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_type: Mapped[str] = mapped_column(String(32), nullable=False)  # snapshot_original, snapshot_annotated, video_clip
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    event: Mapped[SecurityEvent] = relationship(back_populates="evidence")


class EventReview(Base):
    __tablename__ = "event_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("security_events.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    classification: Mapped[str] = mapped_column(String(32), nullable=False)  # correct_detection, false_positive, uncertain, needs_further_review
    notes: Mapped[str] = mapped_column(Text, default="")
    added_to_hard_negatives: Mapped[bool] = mapped_column(Boolean, default=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    event: Mapped[SecurityEvent] = relationship(back_populates="reviews")


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


class NotificationConfig(Base):
    __tablename__ = "notification_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)  # telegram, web_push, windows_toast, email, mqtt
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    send_snapshots: Mapped[bool] = mapped_column(Boolean, default=False)
    cooldown_seconds: Mapped[int] = mapped_column(Integer, default=30)
    min_severity: Mapped[str] = mapped_column(String(16), default="medium")
    event_types: Mapped[list] = mapped_column(JSON, default=list)
    camera_ids: Mapped[list] = mapped_column(JSON, default=list)
    schedule: Mapped[dict] = mapped_column(JSON, default=lambda: {"mode": "always"})
    settings_json: Mapped[dict] = mapped_column(JSON, default=dict)  # non-secret config (chat_id, topic, etc.)
    secret_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class NotificationDelivery(Base):
    __tablename__ = "notification_deliveries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("security_events.id", ondelete="SET NULL"), nullable=True, index=True)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    recipient: Mapped[str] = mapped_column(String(128), default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # sent, failed, retrying, skipped_cooldown
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_message: Mapped[str] = mapped_column(String(255), default="")
    delivered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    event: Mapped[SecurityEvent | None] = relationship(back_populates="deliveries")


# ---------------------------------------------------------------------------
# AI Models, Benchmarks, Datasets, Training & Evaluation
# ---------------------------------------------------------------------------


class AIModel(Base):
    __tablename__ = "ai_models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    family: Mapped[str] = mapped_column(String(32), default="yolo26")
    role: Mapped[str] = mapped_column(String(32), default="primary")  # fallback, primary, verifier, offline_eval
    license: Mapped[str] = mapped_column(String(32), default="AGPL-3.0")
    description: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    versions: Mapped[list[ModelVersion]] = relationship(back_populates="model", cascade="all, delete-orphan")


class ModelVersion(Base):
    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("model_id", "version_tag", name="uq_model_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("ai_models.id", ondelete="CASCADE"), nullable=False)
    version_tag: Mapped[str] = mapped_column(String(64), nullable=False)
    backend: Mapped[str] = mapped_column(String(32), default="openvino")  # openvino, onnx, pytorch
    precision: Mapped[str] = mapped_column(String(16), default="fp16")  # fp32, fp16, int8
    weights_path: Mapped[str] = mapped_column(String(512), nullable=False)
    imgsz: Mapped[int] = mapped_column(Integer, default=640)
    is_production: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    model: Mapped[AIModel] = relationship(back_populates="versions")
    benchmarks: Mapped[list[ModelBenchmark]] = relationship(back_populates="model_version", cascade="all, delete-orphan")


class ModelBenchmark(Base):
    __tablename__ = "model_benchmarks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id", ondelete="CASCADE"), nullable=False)
    device: Mapped[str] = mapped_column(String(32), nullable=False)  # intel:gpu, intel:cpu, cpu
    avg_latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    p95_latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    fps: Mapped[float] = mapped_column(Float, nullable=False)
    cpu_percent: Mapped[float] = mapped_column(Float, default=0.0)
    ram_mb: Mapped[float] = mapped_column(Float, default=0.0)
    sample_count: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str] = mapped_column(Text, default="")
    benchmarked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    model_version: Mapped[ModelVersion] = relationship(back_populates="benchmarks")


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    version: Mapped[str] = mapped_column(String(32), default="v1")
    source_type: Mapped[str] = mapped_column(String(32), default="cctv_local")  # cctv_local, coco, nightowls, exdark, widerperson
    root_path: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    split_strategy: Mapped[str] = mapped_column(String(32), default="by_session")
    class_names: Mapped[list] = mapped_column(JSON, default=lambda: ["person", "car", "motorcycle", "bicycle", "cat", "dog", "bird"])
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    images: Mapped[list[DatasetImage]] = relationship(back_populates="dataset", cascade="all, delete-orphan")


class DatasetImage(Base):
    __tablename__ = "dataset_images"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    session_id: Mapped[str] = mapped_column(String(64), default="default")
    split: Mapped[str] = mapped_column(String(16), default="train")  # train, val, test
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    phash: Mapped[str] = mapped_column(String(32), default="")
    is_negative: Mapped[bool] = mapped_column(Boolean, default=False)
    scenario_tag: Mapped[str] = mapped_column(String(64), default="")
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    dataset: Mapped[Dataset] = relationship(back_populates="images")
    annotations: Mapped[list[DatasetAnnotation]] = relationship(back_populates="image", cascade="all, delete-orphan")


class DatasetAnnotation(Base):
    __tablename__ = "dataset_annotations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    image_id: Mapped[int] = mapped_column(ForeignKey("dataset_images.id", ondelete="CASCADE"), nullable=False, index=True)
    class_id: Mapped[int] = mapped_column(Integer, nullable=False)
    class_name: Mapped[str] = mapped_column(String(64), nullable=False)
    # Normalized YOLO center_x, center_y, width, height
    x_center: Mapped[float] = mapped_column(Float, nullable=False)
    y_center: Mapped[float] = mapped_column(Float, nullable=False)
    width: Mapped[float] = mapped_column(Float, nullable=False)
    height: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="manual")

    image: Mapped[DatasetImage] = relationship(back_populates="annotations")


class TrainingRun(Base):
    __tablename__ = "training_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[int | None] = mapped_column(ForeignKey("datasets.id", ondelete="SET NULL"), nullable=True)
    base_model: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="queued")
    epochs: Mapped[int] = mapped_column(Integer, default=50)
    imgsz: Mapped[int] = mapped_column(Integer, default=640)
    batch_size: Mapped[int] = mapped_column(Integer, default=8)
    learning_rate: Mapped[float] = mapped_column(Float, default=0.001)
    metrics_json: Mapped[dict] = mapped_column(JSON, default=dict)
    output_weights_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_version_id: Mapped[int | None] = mapped_column(ForeignKey("model_versions.id", ondelete="SET NULL"), nullable=True)
    dataset_id: Mapped[int | None] = mapped_column(ForeignKey("datasets.id", ondelete="SET NULL"), nullable=True)
    precision: Mapped[float] = mapped_column(Float, default=0.0)
    recall: Mapped[float] = mapped_column(Float, default=0.0)
    f1_score: Mapped[float] = mapped_column(Float, default=0.0)
    map50: Mapped[float] = mapped_column(Float, default=0.0)
    map50_95: Mapped[float] = mapped_column(Float, default=0.0)
    fp_per_camera_hour: Mapped[float] = mapped_column(Float, default=0.0)
    avg_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    p95_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    breakdown_json: Mapped[dict] = mapped_column(JSON, default=dict)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------------------------------------------------------------------------
# System Settings & Audit Logs
# ---------------------------------------------------------------------------


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value_json: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_time", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource: Mapped[str] = mapped_column(String(128), nullable=False)
    client_ip: Mapped[str] = mapped_column(String(64), default="")
    details_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User | None] = relationship(back_populates="audit_logs")
