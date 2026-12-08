export interface User {
  id: number;
  username: string;
  email: string | null;
  role: string;
  is_active: boolean;
  last_login_at: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: User;
}

export interface TrackBox {
  track_id: string;
  class_name: string;
  confidence: number;
  bbox_xyxy: [number, number, number, number];
  hits: number;
  age_seconds: number;
}

export interface CameraRuntimeState {
  camera_id: number;
  name: string;
  is_test_source: boolean;
  status: string;
  error_message: string;
  fps_actual: number;
  inference_latency_ms: number;
  dropped_frames: number;
  reconnect_count: number;
  frozen_detected: boolean;
  degradation_score: number;
  active_person_count: number;
  uptime_seconds: number;
  tracks: TrackBox[];
}

export interface Camera {
  id: number;
  device_id: number | null;
  name: string;
  location: string;
  description: string;
  manufacturer: string;
  device_type: "dvr" | "nvr" | "ip_camera";
  ip_address: string;
  rtsp_port: number;
  http_port: number;
  channel: number;
  transport: "tcp" | "udp";
  main_stream_redacted: string;
  sub_stream_redacted: string;
  video_encoding: string;
  is_enabled: boolean;
  is_test_source: boolean;
  detection_fps: number;
  ai_model_name: string;
  confidence_threshold: number;
  min_box_area_ratio: number;
  monitoring_schedule: { mode: string };
  status: string;
  runtime: CameraRuntimeState | null;
  created_at: string;
}

export interface DiscoveredDevice {
  ip_address: string;
  discovery_method: string;
  manufacturer: string;
  model: string;
  device_type: "dvr" | "nvr" | "ip_camera";
  rtsp_port: number;
  http_port: number;
  onvif_xaddrs: string[];
  suggested_name: string;
}

export interface NetworkInterfaceInfo {
  name: string;
  ip_address: string;
  netmask: string;
  cidr: string;
  is_virtual: boolean;
}

export interface ConnectionTestResult {
  success: boolean;
  redacted_url: string;
  reachable: boolean;
  rtsp_port_open: boolean;
  authenticated: boolean;
  stream_decoded: boolean;
  error_code: string | null;
  error_message: string | null;
  width: number | null;
  height: number | null;
  codec: string | null;
  fps: number | null;
  connect_latency_ms: number | null;
  time_to_first_frame_ms: number | null;
  preview_jpeg_base64: string | null;
}

export interface NormPoint {
  x: number;
  y: number;
}

export interface DetectionZone {
  id: number;
  camera_id: number;
  name: string;
  zone_type: "intrusion" | "line" | "exclusion" | "privacy_mask" | "presence";
  shape_type: "polygon" | "rectangle" | "line";
  points: NormPoint[];
  direction: "a_to_b" | "b_to_a" | "both";
  confidence_override: number | null;
  priority: "low" | "medium" | "high" | "critical";
  schedule: { mode: string };
  is_enabled: boolean;
  color: string;
}

export interface EventEvidenceItem {
  id: number;
  evidence_type: "snapshot_original" | "snapshot_annotated" | "video_clip";
  file_size_bytes: number;
  sha256_hash: string;
  url: string;
}

export interface SecurityEvent {
  id: number;
  event_uid: string;
  camera_id: number;
  camera_name: string;
  zone_name: string | null;
  event_type: string;
  severity: string;
  confidence: number;
  model_version: string;
  track_id: string | null;
  duration_seconds: number;
  object_class: string;
  is_uncertain: boolean;
  alert_status: string;
  review_status: string;
  notes: string;
  occurred_at: string;
  evidence: EventEvidenceItem[];
}

export interface NotificationConfig {
  id: number;
  channel: "telegram" | "web_push" | "windows_toast" | "email" | "mqtt";
  name: string;
  is_enabled: boolean;
  send_snapshots: boolean;
  cooldown_seconds: number;
  min_severity: string;
  event_types: string[];
  camera_ids: number[];
  schedule: { mode: string };
  settings_json: Record<string, unknown>;
  has_secret: boolean;
}

export interface SystemHealth {
  hostname: string;
  os: string;
  cpu_model: string;
  cpu_cores_logical: number;
  cpu_percent: number;
  ram_total_gb: number;
  ram_used_gb: number;
  ram_percent: number;
  process_ram_mb: number;
  disk_path: string;
  disk_total_gb: number;
  disk_used_gb: number;
  disk_free_gb: number;
  disk_percent: number;
  uptime_seconds: number;
  avg_inference_latency_ms: number;
  ai_devices: {
    torch_version: string;
    openvino_available: boolean;
    openvino_devices: string[];
    onnx_providers: string[];
    recommended_backend: string;
    recommended_device: string;
    devices: string[];
  };
  degraded: boolean;
  warnings: string[];
  database: { ok: boolean; detail: string };
  streams: CameraRuntimeState[];
}
