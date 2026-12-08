import { useState, type MouseEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { apiFetch, withAuthTokenUrl } from "../services/api";
import type { Camera, DetectionZone, NormPoint } from "../types/api";

export function ZonesPage() {
  const qc = useQueryClient();
  const { data: cameras = [] } = useQuery({
    queryKey: ["cameras"],
    queryFn: () => apiFetch<Camera[]>("/api/v1/cameras"),
  });

  const [selectedCamId, setSelectedCamId] = useState<number | null>(null);
  const activeCamId = selectedCamId ?? cameras[0]?.id ?? null;

  const { data: zones = [] } = useQuery({
    queryKey: ["zones", activeCamId],
    queryFn: () => apiFetch<DetectionZone[]>(`/api/v1/zones?camera_id=${activeCamId}`),
    enabled: activeCamId !== null,
  });

  const [zoneName, setZoneName] = useState("Restricted Entrance");
  const [zoneType, setZoneType] = useState<"intrusion" | "line" | "exclusion" | "privacy_mask" | "presence">("intrusion");
  const [shapeType, setShapeType] = useState<"polygon" | "rectangle" | "line">("polygon");
  const [direction, setDirection] = useState<"a_to_b" | "b_to_a" | "both">("both");
  const [priority, setPriority] = useState<"low" | "medium" | "high" | "critical">("high");
  const [draftPoints, setDraftPoints] = useState<NormPoint[]>([]);

  const createZoneMutation = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/zones", {
        method: "POST",
        body: JSON.stringify({
          camera_id: activeCamId,
          name: zoneName,
          zone_type: zoneType,
          shape_type: shapeType,
          points: draftPoints,
          direction,
          priority,
          color: zoneType === "exclusion" ? "#64748b" : zoneType === "privacy_mask" ? "#0f172a" : zoneType === "line" ? "#f59e0b" : "#ef4444",
        }),
      }),
    onSuccess: () => {
      setDraftPoints([]);
      qc.invalidateQueries({ queryKey: ["zones"] });
    },
  });

  const deleteZone = async (id: number) => {
    await apiFetch(`/api/v1/zones/${id}`, { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["zones"] });
  };

  const handleSvgClick = (e: MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = Math.max(0, Math.min(1, Number(((e.clientX - rect.left) / rect.width).toFixed(4))));
    const y = Math.max(0, Math.min(1, Number(((e.clientY - rect.top) / rect.height).toFixed(4))));

    if (shapeType === "line") {
      setDraftPoints((prev) => (prev.length >= 2 ? [{ x, y }] : [...prev, { x, y }]));
    } else if (shapeType === "rectangle") {
      if (draftPoints.length === 0 || draftPoints.length === 4) {
        setDraftPoints([{ x, y }]);
      } else {
        const p0 = draftPoints[0];
        setDraftPoints([p0, { x, y: p0.y }, { x, y }, { x: p0.x, y }]);
      }
    } else {
      setDraftPoints((prev) => [...prev, { x, y }]);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Interactive Detection Zone Editor</h1>
          <p className="text-xs text-slate-400">
            Click on the camera frame to draw normalized polygons, rectangles, tripwire lines, exclusion areas, or privacy masks
          </p>
        </div>
        <select
          value={activeCamId ?? ""}
          onChange={(e) => {
            setSelectedCamId(Number(e.target.value));
            setDraftPoints([]);
          }}
          className="px-3 py-2 rounded-lg bg-zinc-950 border border-slate-700 text-xs text-white"
        >
          {cameras.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </div>

      {!activeCamId ? (
        <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-10 text-center text-sm text-slate-400">
          Add a camera first to configure detection zones.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          {/* Interactive Canvas/SVG */}
          <div className="lg:col-span-2 bg-zinc-950 border border-zinc-800/90 rounded-xl p-4 space-y-3">
            <div className="bg-slate-950 rounded-lg overflow-hidden border border-zinc-800/90 flex items-center justify-center">
              <div className="relative inline-block max-w-full">
                <img
                  src={withAuthTokenUrl(`/api/v1/streams/${activeCamId}/snapshot`)}
                  alt="Camera frame"
                  className="block max-w-full max-h-[65vh] w-auto h-auto select-none"
                  onError={(e) => {
                    (e.currentTarget as HTMLImageElement).style.opacity = "0.1";
                  }}
                />
                <svg
                  viewBox="0 0 100 100"
                  preserveAspectRatio="none"
                  onClick={handleSvgClick}
                  className="absolute inset-0 w-full h-full cursor-crosshair"
                >
                {zones.map((z) => {
                  const pts = z.points.map((p) => `${p.x * 100},${p.y * 100}`).join(" ");
                  if (z.shape_type === "line" && z.points.length >= 2) {
                    return (
                      <line
                        key={z.id}
                        x1={z.points[0].x * 100}
                        y1={z.points[0].y * 100}
                        x2={z.points[1].x * 100}
                        y2={z.points[1].y * 100}
                        stroke={z.color}
                        strokeWidth="0.8"
                      />
                    );
                  }
                  return (
                    <polygon
                      key={z.id}
                      points={pts}
                      fill={z.color}
                      fillOpacity={z.zone_type === "privacy_mask" ? 0.85 : 0.2}
                      stroke={z.color}
                      strokeWidth="0.6"
                    />
                  );
                })}

                {draftPoints.length > 0 && (
                  <>
                    <polyline
                      points={draftPoints.map((p) => `${p.x * 100},${p.y * 100}`).join(" ")}
                      fill="rgba(16,185,129,0.18)"
                      stroke="#10b981"
                      strokeWidth="0.7"
                    />
                    {draftPoints.map((p, idx) => (
                      <circle key={idx} cx={p.x * 100} cy={p.y * 100} r="1.2" fill="#34d399" />
                    ))}
                  </>
                )}
                </svg>
              </div>
            </div>
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Draft vertices: {draftPoints.length}</span>
              <button onClick={() => setDraftPoints([])} className="text-slate-300 hover:text-white underline">
                Clear Draft
              </button>
            </div>
          </div>

          {/* Zone Controls & Saved Zones */}
          <div className="space-y-4">
            <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-4 space-y-3 text-xs">
              <h2 className="text-sm font-semibold text-white">New Zone / Mask</h2>
              <div>
                <label className="block text-slate-400 mb-1">Zone Name</label>
                <input
                  value={zoneName}
                  onChange={(e) => setZoneName(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-slate-700 text-white"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-slate-400 mb-1">Zone Type</label>
                  <select
                    value={zoneType}
                    onChange={(e) => {
                      const val = e.target.value as typeof zoneType;
                      setZoneType(val);
                      if (val === "line") setShapeType("line");
                    }}
                    className="w-full px-2.5 py-2 rounded-lg bg-zinc-900 border border-slate-700 text-white"
                  >
                    <option value="intrusion">Intrusion Zone</option>
                    <option value="line">Line Crossing</option>
                    <option value="presence">Presence Area</option>
                    <option value="exclusion">Exclusion Zone</option>
                    <option value="privacy_mask">Privacy Mask</option>
                  </select>
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Shape</label>
                  <select
                    value={shapeType}
                    onChange={(e) => {
                      setShapeType(e.target.value as typeof shapeType);
                      setDraftPoints([]);
                    }}
                    className="w-full px-2.5 py-2 rounded-lg bg-zinc-900 border border-slate-700 text-white"
                  >
                    <option value="polygon">Polygon</option>
                    <option value="rectangle">Rectangle (2 clicks)</option>
                    <option value="line">Virtual Line (2 clicks)</option>
                  </select>
                </div>
              </div>
              {zoneType === "line" && (
                <div>
                  <label className="block text-slate-400 mb-1">Crossing Direction</label>
                  <select
                    value={direction}
                    onChange={(e) => setDirection(e.target.value as typeof direction)}
                    className="w-full px-2.5 py-2 rounded-lg bg-zinc-900 border border-slate-700 text-white"
                  >
                    <option value="both">Both Directions</option>
                    <option value="a_to_b">A → B Only</option>
                    <option value="b_to_a">B → A Only</option>
                  </select>
                </div>
              )}
              <div>
                <label className="block text-slate-400 mb-1">Alert Priority</label>
                <select
                  value={priority}
                  onChange={(e) => setPriority(e.target.value as typeof priority)}
                  className="w-full px-2.5 py-2 rounded-lg bg-zinc-900 border border-slate-700 text-white"
                >
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
              </div>
              <button
                onClick={() => createZoneMutation.mutate()}
                disabled={draftPoints.length < 2 || createZoneMutation.isPending}
                className="w-full py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-medium flex items-center justify-center gap-1.5"
              >
                <Plus className="w-3.5 h-3.5" /> Save Zone
              </button>
            </div>

            <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-4 space-y-2">
              <h3 className="text-sm font-semibold text-white">Configured Zones ({zones.length})</h3>
              {zones.map((z) => (
                <div key={z.id} className="p-2.5 rounded-lg bg-zinc-900 border border-zinc-800/90 flex items-center justify-between text-xs">
                  <div>
                    <div className="font-medium text-white">{z.name}</div>
                    <div className="text-slate-400">
                      {z.zone_type} • {z.priority}
                    </div>
                  </div>
                  <button onClick={() => deleteZone(z.id)} className="text-rose-400 hover:text-rose-300 p-1">
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
