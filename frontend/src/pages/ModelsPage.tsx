import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Cpu, Play, RotateCcw } from "lucide-react";
import { apiFetch } from "../services/api";

interface ModelsPayload {
  hardware: {
    torch_version: string;
    openvino_available: boolean;
    openvino_devices: string[];
    recommended_backend: string;
    recommended_device: string;
  };
  loaded_runners: Array<{
    model_name: string;
    backend: string;
    device: string;
    imgsz: number;
    warmed_up: boolean;
  }>;
  models: Array<{
    id: number;
    name: string;
    family: string;
    role: string;
    license: string;
    description: string;
    is_active: boolean;
  }>;
}

interface BenchmarkRow {
  id: number;
  model_name: string;
  backend: string;
  device: string;
  avg_latency_ms: number;
  p95_latency_ms: number;
  fps: number;
  cpu_percent: number;
  ram_mb: number;
  sample_count: number;
  benchmarked_at: string;
}

export function ModelsPage() {
  const qc = useQueryClient();
  const [benchModel, setBenchModel] = useState("yolo26s");
  const [benchBackend, setBenchBackend] = useState<"openvino" | "onnx" | "pytorch">("openvino");
  const [benchDevice, setBenchDevice] = useState("AUTO");

  const { data: modelData } = useQuery({
    queryKey: ["ai-models"],
    queryFn: () => apiFetch<ModelsPayload>("/api/v1/models"),
  });

  const { data: benchmarks = [] } = useQuery({
    queryKey: ["ai-benchmarks"],
    queryFn: () => apiFetch<BenchmarkRow[]>("/api/v1/benchmarks"),
  });

  const switchMutation = useMutation({
    mutationFn: (modelName: string) =>
      apiFetch("/api/v1/models/switch", {
        method: "POST",
        body: JSON.stringify({ model_name: modelName, backend: benchBackend, device: benchDevice, imgsz: 640 }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ai-models"] }),
  });

  const rollbackMutation = useMutation({
    mutationFn: () => apiFetch("/api/v1/models/rollback", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ai-models"] }),
  });

  const benchmarkMutation = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/benchmarks/run", {
        method: "POST",
        body: JSON.stringify({
          model_name: benchModel,
          backend: benchBackend,
          device: benchDevice,
          imgsz: 640,
          sample_count: 15,
        }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ai-benchmarks"] }),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">AI Models & Hardware Benchmarks</h1>
          <p className="text-xs text-slate-400">
            Manage YOLO26 candidates, Intel OpenVINO acceleration, live switching, and safe rollback
          </p>
        </div>
        <button
          onClick={() => rollbackMutation.mutate()}
          disabled={rollbackMutation.isPending}
          className="px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1.5"
        >
          <RotateCcw className="w-3.5 h-3.5" /> Rollback Previous Model
        </button>
      </div>

      {modelData && (
        <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-4 text-xs flex flex-wrap gap-6 text-slate-300">
          <div>
            OpenVINO:{" "}
            <strong className="text-emerald-400">
              {modelData.hardware.openvino_available ? modelData.hardware.openvino_devices.join(", ") : "Unavailable"}
            </strong>
          </div>
          <div>
            Recommended Device: <strong className="text-sky-400">{modelData.hardware.recommended_device}</strong>
          </div>
          <div>PyTorch: {modelData.hardware.torch_version}</div>
        </div>
      )}

      {/* Candidate Models */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {modelData?.models.map((m) => (
          <div
            key={m.id}
            className={`p-4 rounded-xl border text-xs space-y-2 ${
              m.is_active ? "bg-emerald-500/10 border-emerald-500/40" : "bg-zinc-950 border-zinc-800/90"
            }`}
          >
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold text-white flex items-center gap-1.5">
                <Cpu className="w-4 h-4 text-emerald-400" /> {m.name}
              </span>
              <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 uppercase text-[10px]">{m.role}</span>
            </div>
            <p className="text-slate-400">{m.description}</p>
            <div className="text-[11px] text-slate-500">License: {m.license}</div>
            <button
              onClick={() => switchMutation.mutate(m.name)}
              disabled={switchMutation.isPending || m.is_active}
              className="w-full py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-white font-medium"
            >
              {m.is_active ? "Active Production Model" : "Activate Model"}
            </button>
          </div>
        ))}
      </div>

      {/* Benchmark Runner & Table */}
      <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm font-semibold text-white">Run Live Hardware Benchmark</h2>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              value={benchModel}
              onChange={(e) => setBenchModel(e.target.value)}
              className="px-3 py-1.5 rounded-lg bg-zinc-900 border border-slate-700 text-white"
            >
              <option value="yolo26n">yolo26n</option>
              <option value="yolo26s">yolo26s</option>
              <option value="yolo26m">yolo26m</option>
            </select>
            <select
              value={benchBackend}
              onChange={(e) => setBenchBackend(e.target.value as typeof benchBackend)}
              className="px-3 py-1.5 rounded-lg bg-zinc-900 border border-slate-700 text-white"
            >
              <option value="openvino">OpenVINO</option>
              <option value="onnx">ONNX Runtime</option>
              <option value="pytorch">PyTorch CPU</option>
            </select>
            <select
              value={benchDevice}
              onChange={(e) => setBenchDevice(e.target.value)}
              className="px-3 py-1.5 rounded-lg bg-zinc-900 border border-slate-700 text-white"
            >
              <option value="AUTO">AUTO</option>
              <option value="intel:gpu">intel:gpu (Iris Xe)</option>
              <option value="intel:cpu">intel:cpu</option>
              <option value="cpu">cpu</option>
            </select>
            <button
              onClick={() => benchmarkMutation.mutate()}
              disabled={benchmarkMutation.isPending}
              className="px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-medium flex items-center gap-1"
            >
              <Play className="w-3.5 h-3.5" />
              {benchmarkMutation.isPending ? "Benchmarking..." : "Run Benchmark"}
            </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 border-b border-zinc-800/90">
              <tr>
                <th className="py-2 pr-3">Model</th>
                <th className="py-2 pr-3">Backend</th>
                <th className="py-2 pr-3">Device</th>
                <th className="py-2 pr-3">Avg Latency</th>
                <th className="py-2 pr-3">P95 Latency</th>
                <th className="py-2 pr-3">Throughput FPS</th>
                <th className="py-2 pr-3">CPU %</th>
                <th className="py-2">RAM MB</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {benchmarks.map((b) => (
                <tr key={b.id} className="text-slate-200">
                  <td className="py-2 pr-3 font-medium">{b.model_name}</td>
                  <td className="py-2 pr-3">{b.backend}</td>
                  <td className="py-2 pr-3">{b.device}</td>
                  <td className="py-2 pr-3">{b.avg_latency_ms} ms</td>
                  <td className="py-2 pr-3">{b.p95_latency_ms} ms</td>
                  <td className="py-2 pr-3 text-emerald-400 font-semibold">{b.fps}</td>
                  <td className="py-2 pr-3">{b.cpu_percent}%</td>
                  <td className="py-2">{b.ram_mb} MB</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
