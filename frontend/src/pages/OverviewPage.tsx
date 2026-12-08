import { useQuery } from "@tanstack/react-query";
import { Activity, AlertTriangle, Camera, Cpu, HardDrive, ShieldAlert, ShieldCheck, Users } from "lucide-react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "../services/api";
import { useLiveStore } from "../stores/liveStore";
import type { Camera as CameraType, SecurityEvent, SystemHealth } from "../types/api";

export function OverviewPage() {
  const liveStates = useLiveStore((s) => s.cameraStates);

  const { data: health } = useQuery({
    queryKey: ["system-health"],
    queryFn: () => apiFetch<SystemHealth>("/api/v1/system/health"),
    refetchInterval: 5000,
  });

  const { data: cameras = [] } = useQuery({
    queryKey: ["cameras"],
    queryFn: () => apiFetch<CameraType[]>("/api/v1/cameras"),
    refetchInterval: 5000,
  });

  const { data: eventStats } = useQuery({
    queryKey: ["event-stats"],
    queryFn: () =>
      apiFetch<{ events_today: number; unreviewed_events: number; false_alarms_reviewed: number }>(
        "/api/v1/events/stats",
      ),
    refetchInterval: 5000,
  });

  const { data: recentEvents = [] } = useQuery({
    queryKey: ["recent-events"],
    queryFn: () => apiFetch<SecurityEvent[]>("/api/v1/events?limit=8"),
    refetchInterval: 5000,
  });

  const onlineCount = cameras.filter((c) => (liveStates[c.id]?.status ?? c.status) === "online").length;
  const offlineCount = cameras.length - onlineCount;
  const activeHumans = Object.values(liveStates).reduce((sum, st) => sum + (st.active_person_count || 0), 0);

  const resourceChart = health
    ? [
        { name: "CPU %", value: health.cpu_percent },
        { name: "RAM %", value: health.ram_percent },
        { name: "Disk %", value: health.disk_percent },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Security Operations Overview</h1>
        <p className="text-xs text-slate-400">Real-time telemetry from local hardware, Hikvision streams, and AI engine</p>
      </div>

      {health?.degraded && (
        <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/40 text-amber-200 text-sm flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
          <div>
            <div className="font-semibold">Degraded Monitoring Warning</div>
            <ul className="list-disc list-inside text-xs mt-1 space-y-0.5">
              {health.warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="Cameras Online"
          value={`${onlineCount} / ${cameras.length}`}
          sub={`${offlineCount} offline`}
          icon={<Camera className="w-5 h-5 text-emerald-400" />}
        />
        <StatCard
          label="Active Humans"
          value={String(activeHumans)}
          sub="Across live streams"
          icon={<Users className="w-5 h-5 text-sky-400" />}
        />
        <StatCard
          label="Events Today"
          value={String(eventStats?.events_today ?? 0)}
          sub={`${eventStats?.unreviewed_events ?? 0} unreviewed • ${eventStats?.false_alarms_reviewed ?? 0} FP`}
          icon={<ShieldAlert className="w-5 h-5 text-amber-400" />}
        />
        <StatCard
          label="AI Inference Latency"
          value={health ? `${health.avg_inference_latency_ms} ms` : "—"}
          sub={health ? `Backend: ${health.ai_devices.recommended_device}` : "Loading"}
          icon={<Cpu className="w-5 h-5 text-violet-400" />}
        />
      </div>

      {/* Middle Row: Hardware & Camera Health */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="bg-[#0b1120] border border-slate-800/80 rounded-xl p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <Activity className="w-4 h-4 text-emerald-400" /> Host Hardware Utilization
            </h2>
            <span className="text-xs text-slate-400">Uptime: {health ? `${Math.floor(health.uptime_seconds / 60)}m` : "—"}</span>
          </div>
          <div className="h-44">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={resourceChart}>
                <XAxis dataKey="name" stroke="#94a3b8" fontSize={12} />
                <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={12} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", color: "#f8fafc" }}
                />
                <Bar dataKey="value" fill="#10b981" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          {health && (
            <div className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-400">
              <div className="flex items-center gap-1.5">
                <HardDrive className="w-3.5 h-3.5 text-slate-500" />
                Free Disk: {health.disk_free_gb} GB
              </div>
              <div>
                RAM: {health.ram_used_gb} / {health.ram_total_gb} GB
              </div>
            </div>
          )}
        </div>

        <div className="lg:col-span-2 bg-[#0b1120] border border-slate-800/80 rounded-xl p-5">
          <h2 className="text-sm font-semibold text-white mb-4 flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-sky-400" /> Camera Health & Pipeline Status
          </h2>
          {cameras.length === 0 ? (
            <div className="text-sm text-slate-400 py-8 text-center">
              No cameras configured yet. Go to <strong>Cameras</strong> to discover or add your Hikvision DVR/NVR channels.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2 pr-3">Camera</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">FPS</th>
                    <th className="py-2 pr-3">Latency</th>
                    <th className="py-2 pr-3">Reconnects</th>
                    <th className="py-2">Model</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {cameras.map((cam) => {
                    const rt = liveStates[cam.id] ?? cam.runtime;
                    const status = rt?.status ?? cam.status;
                    return (
                      <tr key={cam.id} className="text-slate-200">
                        <td className="py-2.5 pr-3 font-medium">
                          {cam.name}
                          {cam.is_test_source && (
                            <span className="ml-2 px-1.5 py-0.5 text-[10px] rounded bg-amber-500/20 text-amber-300">
                              TEST SOURCE
                            </span>
                          )}
                        </td>
                        <td className="py-2.5 pr-3">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
                              status === "online"
                                ? "bg-emerald-500/15 text-emerald-300"
                                : "bg-rose-500/15 text-rose-300"
                            }`}
                          >
                            {status}
                          </span>
                        </td>
                        <td className="py-2.5 pr-3">{rt ? rt.fps_actual.toFixed(1) : "0.0"}</td>
                        <td className="py-2.5 pr-3">{rt ? `${rt.inference_latency_ms} ms` : "—"}</td>
                        <td className="py-2.5 pr-3">{rt?.reconnect_count ?? 0}</td>
                        <td className="py-2.5 text-slate-400">{cam.ai_model_name}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* Recent Security Events */}
      <div className="bg-[#0b1120] border border-slate-800/80 rounded-xl p-5">
        <h2 className="text-sm font-semibold text-white mb-3">Recent Security Events</h2>
        {recentEvents.length === 0 ? (
          <div className="text-xs text-slate-400 py-6 text-center">No security events recorded yet.</div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
            {recentEvents.map((ev) => (
              <div key={ev.id} className="p-3 rounded-lg bg-slate-900/70 border border-slate-800 text-xs space-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-white">{ev.event_type.replace("_", " ")}</span>
                  <span className="px-1.5 py-0.5 rounded bg-rose-500/15 text-rose-300 text-[10px]">
                    {ev.severity}
                  </span>
                </div>
                <div className="text-slate-400">
                  {ev.camera_name} • {ev.zone_name || "Area"}
                </div>
                <div className="flex items-center justify-between text-[11px] text-slate-500 pt-1">
                  <span>Conf: {Math.round(ev.confidence * 100)}%</span>
                  <span>{new Date(ev.occurred_at).toLocaleTimeString()}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function StatCard({ label, value, sub, icon }: { label: string; value: string; sub: string; icon: React.ReactNode }) {
  return (
    <div className="bg-[#0b1120] border border-slate-800/80 rounded-xl p-4 flex items-start justify-between">
      <div>
        <div className="text-xs text-slate-400">{label}</div>
        <div className="text-2xl font-semibold text-white mt-1">{value}</div>
        <div className="text-[11px] text-slate-500 mt-1">{sub}</div>
      </div>
      <div className="p-2.5 rounded-lg bg-slate-900 border border-slate-800">{icon}</div>
    </div>
  );
}
