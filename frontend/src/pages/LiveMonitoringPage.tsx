import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Camera, Eye, EyeOff, Maximize2, Minimize2 } from "lucide-react";
import { apiFetch, withAuthTokenUrl } from "../services/api";
import { useLiveStore } from "../stores/liveStore";
import { useAuthStore } from "../stores/authStore";
import type { Camera as CameraType, DetectionZone } from "../types/api";

const GRID_OPTIONS = [1, 2, 4, 6, 9] as const;

function GridSnapshot({ camera }: { camera: CameraType }) {
  const token = useAuthStore((s) => s.token);
  const [frame, setFrame] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let url: string | undefined;
    let timer: number;
    async function refresh() {
      let delayMs = 200;
      try {
        const response = await fetch(`/api/v1/streams/${camera.id}/snapshot`, {
          headers: { Authorization: `Bearer ${token}` },
          cache: "no-store",
          signal: controller.signal,
        });
        if (!response.ok) throw new Error("Frame unavailable");
        const blob = await response.blob();
        if (controller.signal.aborted) return;
        if (url) URL.revokeObjectURL(url);
        url = URL.createObjectURL(blob);
        setFrame(url);
      } catch {
        delayMs = 1000;
        if (!controller.signal.aborted) setFrame(null);
      }
      if (!controller.signal.aborted) timer = window.setTimeout(refresh, delayMs);
    }
    void refresh();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      if (url) URL.revokeObjectURL(url);
    };
  }, [camera.id, token]);

  return frame
    ? <img src={frame} alt={camera.name} className="absolute inset-0 w-full h-full object-fill" />
    : <span className="text-xs text-slate-400">Waiting for camera frame…</span>;
}

export function LiveMonitoringPage() {
  const [gridCount, setGridCount] = useState<(typeof GRID_OPTIONS)[number]>(4);
  const [aspectRatio, setAspectRatio] = useState("16 / 9");
  const [showOverlay, setShowOverlay] = useState(true);
  const [fullscreenCamId, setFullscreenCamId] = useState<number | null>(null);
  const [selectedMainId, setSelectedMainId] = useState<number | null | undefined>(undefined);
  const [failedMainId, setFailedMainId] = useState<number | null>(null);
  const liveStates = useLiveStore((s) => s.cameraStates);

  const { data: cameras = [] } = useQuery({
    queryKey: ["cameras"],
    queryFn: () => apiFetch<CameraType[]>("/api/v1/cameras"),
  });

  const { data: zones = [] } = useQuery({
    queryKey: ["zones"],
    queryFn: () => apiFetch<DetectionZone[]>("/api/v1/zones"),
  });

  const visibleCameras = fullscreenCamId
    ? cameras.filter((c) => c.id === fullscreenCamId)
    : cameras.slice(0, gridCount);
  const mainId = selectedMainId === undefined
    ? visibleCameras.find((cam) => cam.is_enabled && !cam.is_test_source)?.id
    : selectedMainId;

  const gridColsClass =
    fullscreenCamId || gridCount === 1
      ? "grid-cols-1"
      : gridCount === 2
        ? "grid-cols-1 md:grid-cols-2"
        : gridCount === 4
          ? "grid-cols-1 md:grid-cols-2"
          : "grid-cols-1 md:grid-cols-2 xl:grid-cols-3";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Live Camera Monitoring</h1>
          <p className="text-xs text-slate-400">Low-latency RTSP feeds with synchronized AI vector overlays</p>
        </div>
        <div className="flex items-center gap-2">
          <select aria-label="Camera display aspect ratio" value={aspectRatio}
            onChange={(event) => setAspectRatio(event.target.value)}
            className="rounded border border-zinc-800/90 bg-zinc-950 p-1 text-xs">
            <option value="16 / 9">16:9 widescreen</option>
            <option value="4 / 3">4:3 standard</option>
          </select>
          <div className="flex bg-zinc-950 border border-zinc-800/90 rounded-lg p-1 text-xs">
            {GRID_OPTIONS.map((n) => (
              <button
                key={n}
                onClick={() => {
                  setFullscreenCamId(null);
                  setGridCount(n);
                }}
                className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                  !fullscreenCamId && gridCount === n ? "bg-emerald-600 text-white" : "text-slate-400 hover:text-white"
                }`}
              >
                {n}
              </button>
            ))}
          </div>
          <button
            onClick={() => setShowOverlay((v) => !v)}
            className="px-3 py-1.5 rounded-lg bg-zinc-950 border border-zinc-800/90 text-xs font-medium text-slate-200 hover:border-slate-600 flex items-center gap-1.5"
          >
            {showOverlay ? <Eye className="w-3.5 h-3.5 text-emerald-400" /> : <EyeOff className="w-3.5 h-3.5 text-slate-400" />}
            AI Overlays
          </button>
        </div>
      </div>

      {cameras.length === 0 ? (
        <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-12 text-center text-sm text-slate-400">
          No cameras configured yet. Add a Hikvision camera or test stream under <strong>Cameras</strong>.
        </div>
      ) : (
        <div className={`grid gap-4 ${gridColsClass}`}>
          {visibleCameras.map((cam) => {
            const rt = liveStates[cam.id] ?? cam.runtime;
            const camZones = zones.filter((z) => z.camera_id === cam.id && z.is_enabled);
            const status = rt?.status ?? cam.status;
            const main = mainId === cam.id && !cam.is_test_source;

            return (
              <div
                key={cam.id}
                className="bg-zinc-950 border border-zinc-800/90 hover:border-emerald-500/40 transition-colors rounded-xl overflow-hidden flex flex-col shadow-lg shadow-black/40"
              >
                <div className="px-3.5 py-2.5 border-b border-zinc-800/80 bg-zinc-900/50 flex items-center justify-between text-xs">
                  <div className="flex items-center gap-2">
                    <span
                      className={`w-2 h-2 rounded-full ${
                        status === "online" ? "bg-emerald-400" : "bg-rose-400"
                      }`}
                    />
                    <span className="font-semibold text-white">{cam.name}</span>
                    {cam.is_test_source && (
                      <span className="px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 text-[10px]">TEST</span>
                    )}
                  </div>
                  <div className="flex items-center gap-2 text-slate-400">
                    <span>{rt ? `${rt.fps_actual.toFixed(1)} input FPS · ${rt.inference_latency_ms}ms` : status}</span>
                    {cam.is_enabled && !cam.is_test_source && (
                      <select aria-label={`Video source for ${cam.name}`} value={main ? "main" : "sub"}
                        className="bg-zinc-900" onChange={(e) => {
                          setSelectedMainId(e.target.value === "main" ? cam.id : null);
                          setFailedMainId(null);
                        }}>
                        <option value="main">Main stream</option>
                        <option value="sub">Substream</option>
                      </select>
                    )}
                    <button
                      onClick={() => {
                        setFullscreenCamId(fullscreenCamId === cam.id ? null : cam.id);
                        if (fullscreenCamId === null) setSelectedMainId(cam.id);
                        setFailedMainId(null);
                      }}
                      className="text-slate-400 hover:text-white"
                      title={fullscreenCamId ? "Return to camera grid" : "Expand camera for higher quality"}
                    >
                      {fullscreenCamId === cam.id ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                <div className="relative w-full shrink-0 bg-slate-950 flex items-center justify-center" style={{ aspectRatio }}>
                  {cam.is_enabled && visibleCameras.length > 4 && !main ? (
                    <GridSnapshot camera={cam} />
                  ) : cam.is_enabled && main && failedMainId === cam.id ? (
                    <span className="text-xs text-slate-400">Main stream unavailable. Select Substream to view this camera.</span>
                  ) : cam.is_enabled ? (
                    <img
                      key={main ? "main" : "sub"}
                      onError={main ? () => setFailedMainId(cam.id) : undefined}
                      src={withAuthTokenUrl(`/api/v1/streams/${cam.id}/${main ? "main/mjpeg" : "mjpeg"}`)}
                      alt={cam.name}
                      className="absolute inset-0 w-full h-full object-fill"
                    />
                  ) : (
                    <div className="text-xs text-slate-500 flex flex-col items-center gap-2">
                      <Camera className="w-6 h-6" />
                      <span>Monitoring Disabled</span>
                    </div>
                  )}

                  {/* Crisp SVG Vector Overlay */}
                  {showOverlay && (
                    <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 w-full h-full pointer-events-none">
                      {camZones.map((z) => {
                        if (z.zone_type === "privacy_mask") return null;
                        const ptsStr = z.points.map((p) => `${p.x * 100},${p.y * 100}`).join(" ");
                        if (z.shape_type === "line" && z.points.length >= 2) {
                          return (
                            <line
                              key={z.id}
                              x1={z.points[0].x * 100}
                              y1={z.points[0].y * 100}
                              x2={z.points[1].x * 100}
                              y2={z.points[1].y * 100}
                              stroke={z.color || "#f59e0b"}
                              strokeWidth="0.6"
                            />
                          );
                        }
                        return (
                          <polygon
                            key={z.id}
                            points={ptsStr}
                            fill={z.color || "#ef4444"}
                            fillOpacity="0.12"
                            stroke={z.color || "#ef4444"}
                            strokeWidth="0.45"
                          />
                        );
                      })}

                      {(rt?.tracks ?? []).map((t) => {
                        const [x1, y1, x2, y2] = t.bbox_xyxy;
                        const color = t.class_name === "person" ? "#22c55e" : "#38bdf8";
                        return (
                          <g key={t.track_id}>
                            <rect
                              x={x1 * 100}
                              y={y1 * 100}
                              width={(x2 - x1) * 100}
                              height={(y2 - y1) * 100}
                              fill="none"
                              stroke={color}
                              strokeWidth="0.55"
                            />
                            <text
                              x={x1 * 100}
                              y={Math.max(3, y1 * 100 - 1)}
                              fill={color}
                              fontSize="3"
                              fontWeight="bold"
                            >
                              {`${t.class_name} ${t.track_id} ${Math.round(t.confidence * 100)}%`}
                            </text>
                          </g>
                        );
                      })}
                    </svg>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
