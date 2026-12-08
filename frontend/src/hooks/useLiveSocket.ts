import { useEffect } from "react";
import { useAuthStore } from "../stores/authStore";
import { useLiveStore } from "../stores/liveStore";

export function useLiveSocket() {
  const token = useAuthStore((s) => s.token);
  const { setConnected, setSnapshot, updateCameraState, pushAlert } = useLiveStore();

  useEffect(() => {
    if (!token) return;
    let ws: WebSocket | null = null;
    let closed = false;
    let retryTimer: number | undefined;

    const connect = () => {
      if (closed) return;
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      ws = new WebSocket(`${proto}//${window.location.host}/api/v1/ws/live?token=${encodeURIComponent(token)}`);

      ws.onopen = () => setConnected(true);
      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === "snapshot" && Array.isArray(msg.data)) {
            setSnapshot(msg.data);
          } else if (msg.type === "detections" && msg.data) {
            updateCameraState(msg.data);
          } else if (msg.type === "security_event" && msg.data) {
            pushAlert(msg.data);
            if ("Notification" in window && Notification.permission === "granted") {
              new Notification(`HIK-AI: ${msg.data.event_type}`, {
                body: `${msg.data.camera_name} (${Math.round(msg.data.confidence * 100)}%)`,
              });
            }
          }
        } catch {
          // ignore malformed messages
        }
      };
      ws.onclose = () => {
        setConnected(false);
        if (!closed) {
          retryTimer = window.setTimeout(connect, 3000);
        }
      };
    };

    connect();
    return () => {
      closed = true;
      if (retryTimer) window.clearTimeout(retryTimer);
      ws?.close();
    };
  }, [token, setConnected, setSnapshot, updateCameraState, pushAlert]);
}
