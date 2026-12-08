import { create } from "zustand";
import type { CameraRuntimeState } from "../types/api";

export interface LiveAlertBanner {
  id: number;
  event_uid: string;
  camera_name: string;
  zone_name: string | null;
  event_type: string;
  severity: string;
  confidence: number;
  occurred_at: string;
}

interface LiveState {
  connected: boolean;
  cameraStates: Record<number, CameraRuntimeState>;
  recentAlerts: LiveAlertBanner[];
  setConnected: (connected: boolean) => void;
  setSnapshot: (states: CameraRuntimeState[]) => void;
  updateCameraState: (state: CameraRuntimeState) => void;
  pushAlert: (alert: LiveAlertBanner) => void;
}

export const useLiveStore = create<LiveState>((set) => ({
  connected: false,
  cameraStates: {},
  recentAlerts: [],
  setConnected: (connected) => set({ connected }),
  setSnapshot: (states) =>
    set({
      cameraStates: Object.fromEntries(states.map((s) => [s.camera_id, s])),
    }),
  updateCameraState: (state) =>
    set((prev) => ({
      cameraStates: { ...prev.cameraStates, [state.camera_id]: state },
    })),
  pushAlert: (alert) =>
    set((prev) => ({
      recentAlerts: [alert, ...prev.recentAlerts].slice(0, 12),
    })),
}));
