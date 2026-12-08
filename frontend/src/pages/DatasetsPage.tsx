import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Database, Film, FolderDown } from "lucide-react";
import { apiFetch } from "../services/api";

interface DatasetRow {
  id: number;
  name: string;
  version: string;
  source_type: string;
  root_path: string;
  quality: {
    total_images: number;
    split_counts: Record<string, number>;
    class_distribution: Record<string, number>;
    negative_images: number;
    session_leakage_detected: boolean;
  };
}

export function DatasetsPage() {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [videoPath, setVideoPath] = useState("");
  const [selectedDatasetId, setSelectedDatasetId] = useState<number | null>(null);
  const [exportMsg, setExportMsg] = useState("");

  const { data: datasets = [] } = useQuery({
    queryKey: ["datasets"],
    queryFn: () => apiFetch<DatasetRow[]>("/api/v1/datasets"),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/datasets", {
        method: "POST",
        body: JSON.stringify({ name, source_type: "cctv_local" }),
      }),
    onSuccess: () => {
      setName("");
      qc.invalidateQueries({ queryKey: ["datasets"] });
    },
  });

  const extractMutation = useMutation({
    mutationFn: () =>
      apiFetch(`/api/v1/datasets/${selectedDatasetId}/extract-video`, {
        method: "POST",
        body: JSON.stringify({ video_path: videoPath, interval_seconds: 2.0 }),
      }),
    onSuccess: () => {
      setVideoPath("");
      qc.invalidateQueries({ queryKey: ["datasets"] });
    },
  });

  const exportDataset = async (id: number, format: "yolo" | "cvat") => {
    const res = await apiFetch<{ format: string; path: string }>(`/api/v1/datasets/${id}/export?format=${format}`, {
      method: "POST",
    });
    setExportMsg(`Exported ${res.format.toUpperCase()} dataset to: ${res.path}`);
  };

  const handleCreate = (e: FormEvent) => {
    e.preventDefault();
    createMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Custom CCTV Dataset Management</h1>
        <p className="text-xs text-slate-400">
          Extract deduplicated frames from local CCTV footage, prevent session leakage, and export CVAT/YOLO datasets
        </p>
      </div>

      {exportMsg && (
        <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-200 text-xs">{exportMsg}</div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
        <form onSubmit={handleCreate} className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-4 space-y-3">
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <Database className="w-4 h-4 text-emerald-400" /> Create Local Dataset
          </h2>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            placeholder="e.g. front_gate_night_v1"
            className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-slate-700 text-white"
          />
          <button type="submit" className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-medium">
            Create Dataset
          </button>
        </form>

        <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-4 space-y-3">
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <Film className="w-4 h-4 text-sky-400" /> Extract Deduplicated Video Frames
          </h2>
          <select
            value={selectedDatasetId ?? ""}
            onChange={(e) => setSelectedDatasetId(Number(e.target.value))}
            className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-slate-700 text-white"
          >
            <option value="">Select dataset...</option>
            {datasets.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
          <input
            value={videoPath}
            onChange={(e) => setVideoPath(e.target.value)}
            placeholder="Local MP4/MKV path (e.g. f:\GITHUB\Hik-Ai\storage\recordings\clip.mp4)"
            className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-slate-700 text-white"
          />
          <button
            onClick={() => extractMutation.mutate()}
            disabled={!selectedDatasetId || !videoPath || extractMutation.isPending}
            className="px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-white font-medium"
          >
            Extract & Deduplicate Frames
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {datasets.map((ds) => (
          <div key={ds.id} className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-4 text-xs space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold text-white">
                {ds.name} ({ds.version})
              </span>
              <span className="text-slate-400">{ds.quality.total_images} images</span>
            </div>
            <div className="text-slate-400">
              Splits: {JSON.stringify(ds.quality.split_counts)} • Negatives: {ds.quality.negative_images}
            </div>
            <div className="text-slate-400">
              Session Leakage:{" "}
              <span className={ds.quality.session_leakage_detected ? "text-rose-400" : "text-emerald-400"}>
                {ds.quality.session_leakage_detected ? "Detected" : "None (Clean)"}
              </span>
            </div>
            <div className="flex gap-2 pt-2">
              <button
                onClick={() => exportDataset(ds.id, "yolo")}
                className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-white flex items-center gap-1"
              >
                <FolderDown className="w-3.5 h-3.5" /> Export YOLO
              </button>
              <button
                onClick={() => exportDataset(ds.id, "cvat")}
                className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-white flex items-center gap-1"
              >
                <FolderDown className="w-3.5 h-3.5" /> Export CVAT XML
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
