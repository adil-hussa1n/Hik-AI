import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Search, Trash2 } from "lucide-react";
import { apiFetch, withAuthTokenUrl } from "../services/api";
import type { Camera, SecurityEvent } from "../types/api";

export function EventsPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [cameraId, setCameraId] = useState("");
  const [severity, setSeverity] = useState("");
  const [reviewStatus, setReviewStatus] = useState("");
  const [selectedEvent, setSelectedEvent] = useState<SecurityEvent | null>(null);
  const [notes, setNotes] = useState("");

  const { data: cameras = [] } = useQuery({
    queryKey: ["cameras"],
    queryFn: () => apiFetch<Camera[]>("/api/v1/cameras"),
  });

  const queryParams = new URLSearchParams();
  if (search) queryParams.set("search", search);
  if (cameraId) queryParams.set("camera_id", cameraId);
  if (severity) queryParams.set("severity", severity);
  if (reviewStatus) queryParams.set("review_status", reviewStatus);

  const { data: events = [] } = useQuery({
    queryKey: ["events", search, cameraId, severity, reviewStatus],
    queryFn: () => apiFetch<SecurityEvent[]>(`/api/v1/events?${queryParams.toString()}`),
    refetchInterval: 8000,
  });

  const reviewMutation = useMutation({
    mutationFn: ({ id, classification, hardNeg }: { id: number; classification: string; hardNeg: boolean }) =>
      apiFetch(`/api/v1/events/${id}/review`, {
        method: "POST",
        body: JSON.stringify({ classification, notes, add_to_hard_negatives: hardNeg }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["events"] });
      qc.invalidateQueries({ queryKey: ["event-stats"] });
      setSelectedEvent(null);
      setNotes("");
    },
  });

  const deleteEvent = async (id: number) => {
    await apiFetch(`/api/v1/events/${id}`, { method: "DELETE" });
    qc.invalidateQueries({ queryKey: ["events"] });
    if (selectedEvent?.id === id) setSelectedEvent(null);
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-white">Security Events & Evidence Timeline</h1>
        <p className="text-xs text-slate-400">
          Review incidents, verify detections, inspect snapshots/MP4 clips, and curate hard-negative false positives
        </p>
      </div>

      {/* Filters */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
        <div className="relative">
          <Search className="w-4 h-4 text-slate-500 absolute left-3 top-2.5" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search events, zones, notes..."
            className="w-full pl-9 pr-3 py-2 rounded-lg bg-zinc-950 border border-zinc-800/90 text-white"
          />
        </div>
        <select
          value={cameraId}
          onChange={(e) => setCameraId(e.target.value)}
          className="px-3 py-2 rounded-lg bg-zinc-950 border border-zinc-800/90 text-white"
        >
          <option value="">All Cameras</option>
          {cameras.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <select
          value={severity}
          onChange={(e) => setSeverity(e.target.value)}
          className="px-3 py-2 rounded-lg bg-zinc-950 border border-zinc-800/90 text-white"
        >
          <option value="">All Severities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
        <select
          value={reviewStatus}
          onChange={(e) => setReviewStatus(e.target.value)}
          className="px-3 py-2 rounded-lg bg-zinc-950 border border-zinc-800/90 text-white"
        >
          <option value="">All Review States</option>
          <option value="unreviewed">Unreviewed</option>
          <option value="uncertain">Uncertain Queue</option>
          <option value="correct_detection">Correct Detection</option>
          <option value="false_positive">False Positive</option>
        </select>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 space-y-3">
          {events.length === 0 ? (
            <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-10 text-center text-sm text-slate-400">
              No matching security events found.
            </div>
          ) : (
            events.map((ev) => {
              const thumb = ev.evidence.find((e) => e.evidence_type === "snapshot_annotated") ?? ev.evidence[0];
              return (
                <div
                  key={ev.id}
                  onClick={() => {
                    setSelectedEvent(ev);
                    setNotes(ev.notes || "");
                  }}
                  className={`p-4 rounded-xl border cursor-pointer flex flex-col sm:flex-row gap-4 transition-colors ${
                    selectedEvent?.id === ev.id
                      ? "bg-zinc-900 border-emerald-500/50"
                      : "bg-zinc-950 border-zinc-800/90 hover:border-slate-700"
                  }`}
                >
                  {thumb && thumb.evidence_type !== "video_clip" && (
                    <img
                      src={withAuthTokenUrl(thumb.url)}
                      alt={ev.event_uid}
                      className="w-full sm:w-44 h-28 object-cover rounded-lg border border-zinc-800/90 shrink-0"
                    />
                  )}
                  <div className="flex-1 text-xs space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-white">{ev.event_type.replace("_", " ")}</span>
                      <span className="px-2 py-0.5 rounded-full bg-rose-500/15 text-rose-300 text-[11px]">
                        {ev.severity}
                      </span>
                    </div>
                    <div className="text-slate-300">
                      {ev.camera_name} • Zone: {ev.zone_name || "Area"} • Track {ev.track_id || "—"}
                    </div>
                    <div className="text-slate-400">
                      Confidence: {Math.round(ev.confidence * 100)}% • Review: {ev.review_status} • Model: {ev.model_version}
                    </div>
                    <div className="text-slate-500">{new Date(ev.occurred_at).toLocaleString()}</div>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Inspector & Review Drawer */}
        <div className="bg-zinc-950 border border-zinc-800/90 rounded-xl p-5 space-y-4 h-fit">
          {!selectedEvent ? (
            <div className="text-xs text-slate-400 text-center py-8">Select an event to inspect evidence and submit review.</div>
          ) : (
            <>
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-white">{selectedEvent.event_uid}</h2>
                <button onClick={() => deleteEvent(selectedEvent.id)} className="text-rose-400 hover:text-rose-300">
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>

              {selectedEvent.evidence
                .filter((e) => e.evidence_type === "video_clip")
                .map((clip) => (
                  <video
                    key={clip.id}
                    controls
                    src={withAuthTokenUrl(clip.url)}
                    className="w-full rounded-lg border border-zinc-800/90 bg-black"
                  />
                ))}

              <div className="space-y-1.5 text-xs">
                <div className="font-medium text-slate-300">Evidence Files (SHA-256 Verified)</div>
                {selectedEvent.evidence.map((item) => (
                  <a
                    key={item.id}
                    href={withAuthTokenUrl(item.url)}
                    download
                    className="flex items-center justify-between p-2 rounded bg-zinc-900 border border-zinc-800/90 hover:border-slate-600 text-slate-300"
                  >
                    <span>{item.evidence_type}</span>
                    <Download className="w-3.5 h-3.5" />
                  </a>
                ))}
              </div>

              <div className="space-y-2 text-xs">
                <label className="block text-slate-300">Administrator Notes</label>
                <textarea
                  rows={3}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="w-full p-2.5 rounded-lg bg-zinc-900 border border-slate-700 text-white"
                />
                <div className="grid grid-cols-2 gap-2 pt-1">
                  <button
                    onClick={() =>
                      reviewMutation.mutate({ id: selectedEvent.id, classification: "correct_detection", hardNeg: false })
                    }
                    className="py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-medium"
                  >
                    Correct Detection
                  </button>
                  <button
                    onClick={() =>
                      reviewMutation.mutate({ id: selectedEvent.id, classification: "false_positive", hardNeg: true })
                    }
                    className="py-2 rounded-lg bg-rose-600 hover:bg-rose-500 text-white font-medium"
                  >
                    False Positive (FP)
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
