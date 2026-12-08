import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Send } from "lucide-react";
import { apiFetch } from "../services/api";
import type { NotificationConfig } from "../types/api";

export function NotificationsPage() {
  const qc = useQueryClient();
  const { data: configs = [] } = useQuery({
    queryKey: ["notification-configs"],
    queryFn: () => apiFetch<NotificationConfig[]>("/api/v1/notifications/configs"),
  });

  const { data: deliveries = [] } = useQuery({
    queryKey: ["notification-deliveries"],
    queryFn: () =>
      apiFetch<
        Array<{
          id: number;
          channel: string;
          recipient: string;
          status: string;
          latency_ms: number | null;
          error_message: string;
          delivered_at: string;
        }>
      >("/api/v1/notifications/deliveries"),
  });

  const [channel, setChannel] = useState<"telegram" | "windows_toast" | "mqtt" | "email">("telegram");
  const [name, setName] = useState("Owner Telegram Alerts");
  const [chatId, setChatId] = useState("");
  const [secretToken, setSecretToken] = useState("");
  const [sendSnapshots, setSendSnapshots] = useState(false);
  const [cooldown, setCooldown] = useState(30);
  const [minSeverity, setMinSeverity] = useState("medium");
  const [testMessage, setTestMessage] = useState("");

  const saveMutation = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/notifications/configs", {
        method: "POST",
        body: JSON.stringify({
          channel,
          name,
          is_enabled: true,
          send_snapshots: sendSnapshots,
          cooldown_seconds: Number(cooldown),
          min_severity: minSeverity,
          settings_json: channel === "telegram" ? { chat_id: chatId } : {},
          secret_token: secretToken || null,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["notification-configs"] });
      setSecretToken("");
    },
  });

  const testChannel = async (id: number) => {
    const res = await apiFetch<{ status: string; latency_ms: number; error_message: string }>(
      `/api/v1/notifications/test/${id}`,
      { method: "POST" },
    );
    setTestMessage(`Test result: ${res.status} (${res.latency_ms}ms) ${res.error_message || ""}`);
  };

  const requestBrowserPermission = async () => {
    if ("Notification" in window) {
      await Notification.requestPermission();
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    saveMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Real-Time Notification Center</h1>
          <p className="text-xs text-slate-400">
            Configure Telegram Bot alerts (optional snapshot upload), Windows Desktop Toast, Browser alerts, MQTT & SMTP
          </p>
        </div>
        <button
          onClick={requestBrowserPermission}
          className="px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1.5"
        >
          <Bell className="w-3.5 h-3.5 text-emerald-400" /> Enable Browser Notifications
        </button>
      </div>

      {testMessage && (
        <div className="p-3 rounded-lg bg-sky-500/10 border border-sky-500/30 text-sky-200 text-xs">{testMessage}</div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form onSubmit={handleSubmit} className="bg-[#0b1120] border border-slate-800 rounded-xl p-5 space-y-4 text-xs">
          <h2 className="text-sm font-semibold text-white">Add / Update Notification Channel</h2>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-slate-400 mb-1">Channel</label>
              <select
                value={channel}
                onChange={(e) => setChannel(e.target.value as typeof channel)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
              >
                <option value="telegram">Telegram Bot API</option>
                <option value="windows_toast">Windows Desktop Toast</option>
                <option value="mqtt">MQTT / Home Assistant</option>
                <option value="email">Email (SMTP)</option>
              </select>
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Display Name</label>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
              />
            </div>
            {channel === "telegram" && (
              <>
                <div>
                  <label className="block text-slate-400 mb-1">Telegram Chat ID</label>
                  <input
                    value={chatId}
                    onChange={(e) => setChatId(e.target.value)}
                    placeholder="e.g. 123456789"
                    className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Bot Token (stored in OS vault)</label>
                  <input
                    type="password"
                    value={secretToken}
                    onChange={(e) => setSecretToken(e.target.value)}
                    placeholder="123456:ABC-DEF..."
                    className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
                  />
                </div>
              </>
            )}
            <div>
              <label className="block text-slate-400 mb-1">Cooldown (seconds)</label>
              <input
                type="number"
                value={cooldown}
                onChange={(e) => setCooldown(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
              />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">Minimum Severity</label>
              <select
                value={minSeverity}
                onChange={(e) => setMinSeverity(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-white"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>
          </div>
          <label className="flex items-center gap-2 text-slate-300">
            <input type="checkbox" checked={sendSnapshots} onChange={(e) => setSendSnapshots(e.target.checked)} />
            Attach event snapshot when sending external alerts (opt-in privacy control)
          </label>
          <button
            type="submit"
            disabled={saveMutation.isPending}
            className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-medium"
          >
            Save Notification Channel
          </button>
        </form>

        <div className="bg-[#0b1120] border border-slate-800 rounded-xl p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Configured Channels ({configs.length})</h2>
          {configs.map((c) => (
            <div key={c.id} className="p-3 rounded-lg bg-slate-900 border border-slate-800 flex items-center justify-between text-xs">
              <div>
                <div className="font-semibold text-white">{c.name}</div>
                <div className="text-slate-400">
                  {c.channel} • Cooldown {c.cooldown_seconds}s • Snapshots: {c.send_snapshots ? "On" : "Off"}
                </div>
              </div>
              <button
                onClick={() => testChannel(c.id)}
                className="px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white flex items-center gap-1"
              >
                <Send className="w-3 h-3" /> Test
              </button>
            </div>
          ))}

          <h3 className="text-sm font-semibold text-white pt-3">Recent Deliveries</h3>
          <div className="space-y-1.5 max-h-48 overflow-y-auto text-xs">
            {deliveries.map((d) => (
              <div key={d.id} className="flex justify-between p-2 rounded bg-slate-900/60 text-slate-300">
                <span>
                  {d.channel} ({d.status})
                </span>
                <span className="text-slate-500">{d.latency_ms ? `${d.latency_ms}ms` : d.error_message || "—"}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
