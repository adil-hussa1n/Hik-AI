import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Pencil, Plus, Radar, RefreshCw, Trash2, Video, Wifi, XCircle } from "lucide-react";
import { apiFetch } from "../services/api";
import type { Camera, ConnectionTestResult, DiscoveredDevice, NetworkInterfaceInfo } from "../types/api";

export function CamerasPage() {
  const qc = useQueryClient();
  const [showWizard, setShowWizard] = useState(false);
  const [editingCameraId, setEditingCameraId] = useState<number | null>(null);
  const [selectedCidr, setSelectedCidr] = useState("");
  const [discoveryRes, setDiscoveryRes] = useState<{ interfaces: NetworkInterfaceInfo[]; devices: DiscoveredDevice[] } | null>(
    null,
  );
  const [testResult, setTestResult] = useState<ConnectionTestResult | null>(null);

  const [form, setForm] = useState({
    name: "",
    location: "",
    manufacturer: "Hikvision",
    device_type: "dvr" as "dvr" | "nvr" | "ip_camera",
    ip_address: "",
    rtsp_port: 554,
    http_port: 80,
    username: "admin",
    password: "",
    channel: 1,
    transport: "tcp" as "tcp" | "udp",
    custom_main_path: "",
    custom_sub_path: "",
    video_encoding: "h264",
    detection_fps: 4,
    ai_model_name: "yolo26s",
    confidence_threshold: 0.4,
    monitoring_mode: "always",
    description: "",
  });

  const { data: cameras = [] } = useQuery({
    queryKey: ["cameras"],
    queryFn: () => apiFetch<Camera[]>("/api/v1/cameras"),
  });

  const { data: interfaces = [] } = useQuery({
    queryKey: ["network-interfaces"],
    queryFn: () => apiFetch<NetworkInterfaceInfo[]>("/api/v1/discovery/interfaces"),
  });

  const scanMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ interfaces: NetworkInterfaceInfo[]; devices: DiscoveredDevice[] }>("/api/v1/discovery/scan", {
        method: "POST",
        body: JSON.stringify({ subnet_cidr: selectedCidr || null }),
      }),
    onSuccess: (data) => setDiscoveryRes(data),
  });

  const testMutation = useMutation({
    mutationFn: () =>
      apiFetch<ConnectionTestResult>("/api/v1/cameras/test-connection", {
        method: "POST",
        body: JSON.stringify({
          ip_address: form.ip_address,
          rtsp_port: Number(form.rtsp_port),
          username: form.username,
          password: form.password,
          channel: Number(form.channel),
          stream_type: "sub",
          custom_path: form.custom_sub_path || null,
          transport: form.transport,
        }),
      }),
    onSuccess: (data) => setTestResult(data),
  });

  const saveMutation = useMutation({
    mutationFn: () => {
      if (editingCameraId !== null) {
        const patchBody: Record<string, unknown> = {
          name: form.name,
          location: form.location,
          ip_address: form.ip_address,
          rtsp_port: Number(form.rtsp_port),
          http_port: Number(form.http_port),
          channel: Number(form.channel),
          transport: form.transport,
          custom_main_path: form.custom_main_path || null,
          custom_sub_path: form.custom_sub_path || null,
          detection_fps: Number(form.detection_fps),
          ai_model_name: form.ai_model_name,
          confidence_threshold: Number(form.confidence_threshold),
          monitoring_schedule: { mode: form.monitoring_mode },
          description: form.description,
        };
        if (form.password) patchBody.password = form.password;
        if (form.username) patchBody.username = form.username;
        return apiFetch<Camera>(`/api/v1/cameras/${editingCameraId}`, {
          method: "PATCH",
          body: JSON.stringify(patchBody),
        });
      }
      return apiFetch<Camera>("/api/v1/cameras", {
        method: "POST",
        body: JSON.stringify({
          name: form.name,
          location: form.location,
          manufacturer: form.manufacturer,
          device_type: form.device_type,
          ip_address: form.ip_address,
          rtsp_port: Number(form.rtsp_port),
          http_port: Number(form.http_port),
          username: form.username,
          password: form.password,
          channel: Number(form.channel),
          transport: form.transport,
          custom_main_path: form.custom_main_path || null,
          custom_sub_path: form.custom_sub_path || null,
          video_encoding: form.video_encoding,
          detection_fps: Number(form.detection_fps),
          ai_model_name: form.ai_model_name,
          confidence_threshold: Number(form.confidence_threshold),
          monitoring_schedule: { mode: form.monitoring_mode },
          description: form.description,
          is_enabled: true,
        }),
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cameras"] });
      setShowWizard(false);
      setEditingCameraId(null);
      setTestResult(null);
      setForm((f) => ({ ...f, name: "", password: "" }));
    },
  });

  const toggleCamera = async (cam: Camera) => {
    await apiFetch(`/api/v1/cameras/${cam.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_enabled: !cam.is_enabled }),
    });
    qc.invalidateQueries({ queryKey: ["cameras"] });
  };

  const restartCamera = async (id: number) => {
    await apiFetch(`/api/v1/cameras/${id}/restart`, { method: "POST" });
    qc.invalidateQueries({ queryKey: ["cameras"] });
  };

  const deleteCamera = async (id: number) => {
    await apiFetch(`/api/v1/cameras/${id}`, { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["cameras"] });
  };

  const handleSave = (e: FormEvent) => {
    e.preventDefault();
    saveMutation.mutate();
  };

  const previewSubChannel = Number(form.channel) * 100 + 2;
  const previewMainChannel = Number(form.channel) * 100 + 1;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Camera Management & Hikvision Discovery</h1>
          <p className="text-xs text-slate-400">
            Non-invasive RTSP integration — existing DVR/NVR recording remains independent
          </p>
        </div>
        <button
          onClick={() => {
            setEditingCameraId(null);
            setShowWizard((v) => !v);
          }}
          className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-medium flex items-center gap-2"
        >
          <Plus className="w-4 h-4" /> Add Camera
        </button>
      </div>

      {/* Discovery Panel */}
      <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <Radar className="w-4 h-4 text-sky-400" /> Authorized Local Device Discovery (ONVIF WS-Discovery + LAN)
            </h2>
            <p className="text-xs text-slate-400">Detects local Hikvision DVR/NVR and IP cameras without credential guessing</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={selectedCidr}
              onChange={(e) => setSelectedCidr(e.target.value)}
              className="px-3 py-1.5 rounded-lg bg-zinc-900 border border-slate-700 text-xs text-white"
            >
              <option value="">ONVIF Multicast Only</option>
              {interfaces
                .filter((i) => !i.is_virtual)
                .map((i) => (
                  <option key={i.ip_address} value={i.cidr}>
                    {i.name}: {i.cidr}
                  </option>
                ))}
            </select>
            <button
              onClick={() => scanMutation.mutate()}
              disabled={scanMutation.isPending}
              className="px-3.5 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-xs font-medium text-white flex items-center gap-1.5"
            >
              <Wifi className="w-3.5 h-3.5" />
              {scanMutation.isPending ? "Scanning..." : "Scan Local Network"}
            </button>
          </div>
        </div>

        {discoveryRes && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {discoveryRes.devices.length === 0 ? (
              <div className="col-span-full text-xs text-slate-400">
                No ONVIF/RTSP devices responded. Ensure your DVR/NVR has ONVIF or RTSP enabled, or use Manual Add Camera.
              </div>
            ) : (
              discoveryRes.devices.map((dev) => (
                <div key={dev.ip_address} className="p-3 rounded-lg bg-zinc-900 border border-zinc-800/90 text-xs space-y-1.5">
                  <div className="font-semibold text-white">{dev.suggested_name}</div>
                  <div className="text-slate-400">
                    IP: {dev.ip_address} • Type: {dev.device_type.toUpperCase()} • {dev.discovery_method}
                  </div>
                  <button
                    onClick={() => {
                      setForm((f) => ({
                        ...f,
                        name: dev.suggested_name,
                        manufacturer: dev.manufacturer,
                        device_type: dev.device_type,
                        ip_address: dev.ip_address,
                        rtsp_port: dev.rtsp_port,
                        http_port: dev.http_port,
                      }));
                      setShowWizard(true);
                    }}
                    className="mt-1 px-2.5 py-1 rounded bg-emerald-600/20 text-emerald-300 border border-emerald-500/30 hover:bg-emerald-600/30"
                  >
                    Configure Channel
                  </button>
                </div>
              ))
            )}
          </div>
        )}
      </div>

      {/* Add / Edit Camera Wizard */}
      {showWizard && (
        <form onSubmit={handleSave} className="bg-zinc-950 border border-emerald-500/30 rounded-xl p-6 space-y-5">
          <h2 className="text-base font-semibold text-white">
            {editingCameraId !== null ? "Edit Camera Settings" : "Add Hikvision Camera / DVR Channel"}
          </h2>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
            <Field label="Camera Name *" value={form.name} onChange={(v) => setForm({ ...form, name: v })} required placeholder="Front Gate" />
            <Field label="Location" value={form.location} onChange={(v) => setForm({ ...form, location: v })} placeholder="Main Entrance" />
            <SelectField
              label="Device Type"
              value={form.device_type}
              onChange={(v) => setForm({ ...form, device_type: v as "dvr" | "nvr" | "ip_camera" })}
              options={[
                ["dvr", "Hikvision DVR"],
                ["nvr", "Hikvision NVR"],
                ["ip_camera", "IP Camera"],
              ]}
            />
            <Field label="IP Address *" value={form.ip_address} onChange={(v) => setForm({ ...form, ip_address: v })} required placeholder="192.168.0.100" />
            <Field label="RTSP Port" type="number" value={String(form.rtsp_port)} onChange={(v) => setForm({ ...form, rtsp_port: Number(v) })} />
            <Field label="HTTP/ISAPI Port" type="number" value={String(form.http_port)} onChange={(v) => setForm({ ...form, http_port: Number(v) })} />
            <Field label="Username" value={form.username} onChange={(v) => setForm({ ...form, username: v })} />
            <Field label="Password (stored in Windows Credential Manager)" type="password" value={form.password} onChange={(v) => setForm({ ...form, password: v })} />
            <Field label="Camera Channel (1, 2, 3...)" type="number" value={String(form.channel)} onChange={(v) => setForm({ ...form, channel: Number(v) })} />
            <SelectField
              label="RTSP Transport"
              value={form.transport}
              onChange={(v) => setForm({ ...form, transport: v as "tcp" | "udp" })}
              options={[
                ["tcp", "TCP (Recommended)"],
                ["udp", "UDP"],
              ]}
            />
            <SelectField
              label="AI Model"
              value={form.ai_model_name}
              onChange={(v) => setForm({ ...form, ai_model_name: v })}
              options={[
                ["yolo26s", "YOLO26s (Primary Recommended)"],
                ["yolo26n", "YOLO26n (Low Resource)"],
                ["yolo26m", "YOLO26m (High Accuracy)"],
              ]}
            />
            <Field label="Detection FPS" type="number" value={String(form.detection_fps)} onChange={(v) => setForm({ ...form, detection_fps: Number(v) })} />
            <Field label="Confidence Threshold (0.1–0.95)" type="number" step="0.05" value={String(form.confidence_threshold)} onChange={(v) => setForm({ ...form, confidence_threshold: Number(v) })} />
            <SelectField
              label="Monitoring Schedule"
              value={form.monitoring_mode}
              onChange={(v) => setForm({ ...form, monitoring_mode: v })}
              options={[
                ["always", "24/7 Continuous"],
                ["nighttime", "Nighttime Enhanced (18:00–06:00)"],
                ["daytime", "Daytime Only"],
              ]}
            />
            <Field label="Custom Substream Path (optional)" value={form.custom_sub_path} onChange={(v) => setForm({ ...form, custom_sub_path: v })} placeholder={`/Streaming/Channels/${previewSubChannel}`} />
          </div>

          <div className="p-3 rounded-lg bg-zinc-900 border border-zinc-800/90 text-xs text-slate-400">
            Generated Paths — Main: <code>/Streaming/Channels/{previewMainChannel}</code> • Substream (AI):{" "}
            <code>{form.custom_sub_path || `/Streaming/Channels/${previewSubChannel}`}</code>
          </div>

          {/* Test Connection */}
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => testMutation.mutate()}
              disabled={!form.ip_address || testMutation.isPending}
              className="px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-white text-xs font-medium"
            >
              {testMutation.isPending ? "Testing RTSP & Decoding Frame..." : "Test Connection & Live Preview"}
            </button>
            <button
              type="submit"
              disabled={saveMutation.isPending}
              className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-xs font-medium"
            >
              {saveMutation.isPending ? "Saving..." : "Save Camera"}
            </button>
          </div>

          {testResult && (
            <div
              className={`p-4 rounded-xl border text-xs grid grid-cols-1 md:grid-cols-2 gap-4 ${
                testResult.success ? "bg-emerald-500/10 border-emerald-500/30" : "bg-rose-500/10 border-rose-500/30"
              }`}
            >
              <div className="space-y-1.5">
                <div className="flex items-center gap-2 font-semibold text-sm text-white">
                  {testResult.success ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                  ) : (
                    <XCircle className="w-4 h-4 text-rose-400" />
                  )}
                  {testResult.success ? "RTSP Connection & Video Decode Verified" : testResult.error_code}
                </div>
                {testResult.error_message && <p className="text-rose-200">{testResult.error_message}</p>}
                <div className="text-slate-300">URL: {testResult.redacted_url}</div>
                <div className="text-slate-400">
                  Resolution: {testResult.width ?? "—"}x{testResult.height ?? "—"} • Codec: {testResult.codec ?? "—"} • FPS:{" "}
                  {testResult.fps ?? "—"}
                </div>
                <div className="text-slate-400">
                  Connect: {testResult.connect_latency_ms ?? "—"} ms • First Frame:{" "}
                  {testResult.time_to_first_frame_ms ?? "—"} ms
                </div>
              </div>
              {testResult.preview_jpeg_base64 && (
                <img
                  src={`data:image/jpeg;base64,${testResult.preview_jpeg_base64}`}
                  alt="Live RTSP preview"
                  className="rounded-lg border border-slate-700 max-h-48 object-contain mx-auto"
                />
              )}
            </div>
          )}
        </form>
      )}

      {/* Existing Cameras List */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {cameras.map((cam) => (
          <div key={cam.id} className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-4 space-y-3">
            <div className="flex items-start justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <Video className="w-4 h-4 text-emerald-400" />
                  <span className="font-semibold text-white">{cam.name}</span>
                  <span className="text-xs text-slate-400">({cam.location || "No location"})</span>
                </div>
                <div className="text-xs text-slate-400 mt-1">
                  {cam.manufacturer} {cam.device_type.toUpperCase()} • Ch {cam.channel} • {cam.sub_stream_redacted}
                </div>
              </div>
              <span
                className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
                  cam.status === "online" ? "bg-emerald-500/15 text-emerald-300" : "bg-slate-800 text-slate-300"
                }`}
              >
                {cam.status}
              </span>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-zinc-800/90 text-xs">
              <div className="text-slate-400">
                {cam.ai_model_name} • {cam.detection_fps} FPS • Conf {Math.round(cam.confidence_threshold * 100)}%
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => {
                    setEditingCameraId(cam.id);
                    setTestResult(null);
                    setForm((f) => ({
                      ...f,
                      name: cam.name,
                      location: cam.location || "",
                      manufacturer: cam.manufacturer,
                      device_type: cam.device_type,
                      ip_address: cam.ip_address,
                      rtsp_port: cam.rtsp_port,
                      http_port: cam.http_port,
                      channel: cam.channel,
                      transport: cam.transport,
                      password: "",
                      detection_fps: cam.detection_fps,
                      ai_model_name: cam.ai_model_name,
                      confidence_threshold: cam.confidence_threshold,
                      monitoring_mode: cam.monitoring_schedule?.mode || "always",
                      description: cam.description || "",
                    }));
                    setShowWizard(true);
                  }}
                  className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200"
                  title="Edit Camera"
                >
                  <Pencil className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={() => toggleCamera(cam)}
                  className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200"
                >
                  {cam.is_enabled ? "Disable" : "Enable"}
                </button>
                <button
                  onClick={() => restartCamera(cam.id)}
                  className="p-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200"
                  title="Restart Stream"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={() => deleteCamera(cam.id)}
                  className="p-1.5 rounded bg-rose-500/10 hover:bg-rose-500/20 text-rose-400"
                  title="Delete Camera"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function Field({
  label,
  value,
  onChange,
  type = "text",
  required = false,
  placeholder = "",
  step,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: string;
  required?: boolean;
  placeholder?: string;
  step?: string;
}) {
  return (
    <div>
      <label className="block text-slate-300 mb-1">{label}</label>
      <input
        type={type}
        required={required}
        step={step}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-slate-700 text-white focus:outline-none focus:border-emerald-500"
      />
    </div>
  );
}

function SelectField({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: [string, string][];
}) {
  return (
    <div>
      <label className="block text-slate-300 mb-1">{label}</label>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-slate-700 text-white focus:outline-none focus:border-emerald-500"
      >
        {options.map(([val, text]) => (
          <option key={val} value={val}>
            {text}
          </option>
        ))}
      </select>
    </div>
  );
}
