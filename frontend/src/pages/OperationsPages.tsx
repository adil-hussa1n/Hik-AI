import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Activity, Database, Lock, Shield, Sliders } from "lucide-react";
import { apiFetch } from "../services/api";
import type { SystemHealth } from "../types/api";

export function TrainingPage() {
  const { data: runs = [] } = useQuery({
    queryKey: ["training-runs"],
    queryFn: () =>
      apiFetch<Array<{ id: number; base_model: string; status: string; epochs: number; started_at: string }>>(
        "/api/v1/training",
      ),
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-white">Model Training & Fine-Tuning</h1>
        <p className="text-xs text-slate-400">
          Transfer learning on curated local CCTV datasets (never uploads private footage to cloud automatically)
        </p>
      </div>
      <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-5 text-xs space-y-3 text-slate-300">
        <p>
          Start with pretrained <code>yolo26s</code> OpenVINO inference, review real false alarms, export your labeled dataset, and run{" "}
          <code>python ai/training/finetune.py --data &lt;data.yaml&gt; --model yolo26s.pt --epochs 30</code>.
        </p>
        <div className="font-semibold text-white pt-2">Recorded Training Runs ({runs.length})</div>
        {runs.length === 0 ? (
          <div className="text-slate-500">No custom fine-tuning runs started yet.</div>
        ) : (
          runs.map((r) => (
            <div key={r.id} className="p-2.5 rounded bg-zinc-900 border border-zinc-800/90 flex justify-between">
              <span>
                #{r.id} • {r.base_model} ({r.epochs} epochs)
              </span>
              <span>{r.status}</span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

export function EvaluationPage() {
  const { data: evals = [] } = useQuery({
    queryKey: ["evaluations"],
    queryFn: () =>
      apiFetch<
        Array<{
          id: number;
          precision: number;
          recall: number;
          f1_score: number;
          map50: number;
          map50_95: number;
          fp_per_camera_hour: number;
          avg_latency_ms: number;
          p95_latency_ms: number;
        }>
      >("/api/v1/evaluation"),
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-white">Model Evaluation & QA Metrics</h1>
        <p className="text-xs text-slate-400">
          Measured Precision, Recall, F1, mAP50, mAP50-95, and false positives per camera-hour on unseen CCTV splits
        </p>
      </div>
      <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-5 text-xs">
        {evals.length === 0 ? (
          <div className="text-slate-400 flex items-center gap-2">
            <Sliders className="w-4 h-4 text-sky-400" />
            Run <code>python ai/evaluation/evaluate_model.py --weights ... --data ... --split test</code> after preparing an unseen test split.
          </div>
        ) : (
          <table className="w-full text-left">
            <thead className="text-slate-400 border-b border-zinc-800/90">
              <tr>
                <th className="py-2">Precision</th>
                <th className="py-2">Recall</th>
                <th className="py-2">F1</th>
                <th className="py-2">mAP50</th>
                <th className="py-2">mAP50-95</th>
                <th className="py-2">FP / Cam-Hr</th>
              </tr>
            </thead>
            <tbody>
              {evals.map((e) => (
                <tr key={e.id} className="border-t border-zinc-800/90/60">
                  <td className="py-2">{e.precision}</td>
                  <td className="py-2">{e.recall}</td>
                  <td className="py-2">{e.f1_score}</td>
                  <td className="py-2">{e.map50}</td>
                  <td className="py-2">{e.map50_95}</td>
                  <td className="py-2">{e.fp_per_camera_hour}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

export function SystemHealthPage() {
  const { data: health } = useQuery({
    queryKey: ["system-health"],
    queryFn: () => apiFetch<SystemHealth>("/api/v1/system/health"),
    refetchInterval: 4000,
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-white">System Health & Diagnostics</h1>
        <p className="text-xs text-slate-400">Live host CPU, RAM, storage, SQLite WAL status, and AI device capabilities</p>
      </div>
      {health && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-5 space-y-2">
            <div className="text-sm font-semibold text-white flex items-center gap-2">
              <Activity className="w-4 h-4 text-emerald-400" /> Host Compute
            </div>
            <div>Hostname: {health.hostname} ({health.os})</div>
            <div>CPU: {health.cpu_model} ({health.cpu_cores_logical} threads) — {health.cpu_percent}%</div>
            <div>RAM: {health.ram_used_gb} / {health.ram_total_gb} GB ({health.ram_percent}%)</div>
            <div>Backend Process RAM: {health.process_ram_mb} MB</div>
          </div>
          <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-5 space-y-2">
            <div className="text-sm font-semibold text-white flex items-center gap-2">
              <Database className="w-4 h-4 text-sky-400" /> Storage & Database
            </div>
            <div>Storage Root: {health.disk_path}</div>
            <div>Disk Free: {health.disk_free_gb} / {health.disk_total_gb} GB ({health.disk_percent}% used)</div>
            <div>SQLite WAL Integrity: {health.database.ok ? "OK" : health.database.detail}</div>
            <div>OpenVINO Devices: {health.ai_devices.openvino_devices.join(", ") || "CPU only"}</div>
          </div>
        </div>
      )}
    </div>
  );
}

export function SecurityPage() {
  const { data: logs = [] } = useQuery({
    queryKey: ["audit-logs"],
    queryFn: () =>
      apiFetch<Array<{ id: number; action: string; resource: string; client_ip: string; created_at: string }>>(
        "/api/v1/auth/audit-logs",
      ),
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-white">Security & Audit Logs</h1>
        <p className="text-xs text-slate-400">
          Argon2id auth, Windows Credential Manager vault, zero RTSP public exposure, and immutable audit trail
        </p>
      </div>
      <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-5 space-y-3 text-xs">
        <div className="flex items-center gap-2 text-emerald-300 font-medium">
          <Lock className="w-4 h-4" />
          All camera passwords are encrypted in Windows Credential Manager and redacted from logs & APIs.
        </div>
        <div className="overflow-x-auto pt-2">
          <table className="w-full text-left">
            <thead className="text-slate-400 border-b border-zinc-800/90">
              <tr>
                <th className="py-2">Time</th>
                <th className="py-2">Action</th>
                <th className="py-2">Resource</th>
                <th className="py-2">Client IP</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {logs.map((l) => (
                <tr key={l.id}>
                  <td className="py-2 text-slate-400">{new Date(l.created_at).toLocaleString()}</td>
                  <td className="py-2 text-white font-medium">{l.action}</td>
                  <td className="py-2 text-slate-300">{l.resource}</td>
                  <td className="py-2 text-slate-400">{l.client_ip}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function SettingsPage() {
  const [backupMsg, setBackupMsg] = useState("");
  const { data: settings } = useQuery({
    queryKey: ["settings"],
    queryFn: () => apiFetch<Record<string, unknown>>("/api/v1/settings"),
  });

  const backupMutation = useMutation({
    mutationFn: () => apiFetch<{ backup_path: string; size_bytes: number }>("/api/v1/system/backup", { method: "POST" }),
    onSuccess: (d) => setBackupMsg(`Database backup created: ${d.backup_path} (${Math.round(d.size_bytes / 1024)} KB)`),
  });

  const retentionMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ deleted_files: number; reclaimed_mb: number }>("/api/v1/evidence/retention/run", { method: "POST" }),
    onSuccess: (d) => setBackupMsg(`Retention pruned ${d.deleted_files} files (${d.reclaimed_mb} MB reclaimed)`),
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-white">Platform Settings & Maintenance</h1>
        <p className="text-xs text-slate-400">Timezone (Asia/Dhaka), retention quotas, and SQLite WAL backups</p>
      </div>

      {backupMsg && (
        <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-200 text-xs">{backupMsg}</div>
      )}

      <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-5 space-y-4 text-xs">
        <div className="flex flex-wrap gap-3">
          <button
            onClick={() => backupMutation.mutate()}
            className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-medium flex items-center gap-1.5"
          >
            <Shield className="w-3.5 h-3.5" /> Create Database Backup
          </button>
          <button
            onClick={() => retentionMutation.mutate()}
            className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-white font-medium"
          >
            Run Evidence Retention Cleanup
          </button>
        </div>
        <pre className="p-3 rounded-lg bg-slate-950 border border-zinc-800/90 text-slate-300 overflow-x-auto">
          {JSON.stringify(settings ?? {}, null, 2)}
        </pre>
      </div>
    </div>
  );
}
