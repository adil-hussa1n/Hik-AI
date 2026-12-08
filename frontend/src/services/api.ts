import { useAuthStore } from "../stores/authStore";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = useAuthStore.getState().token;
  const headers = new Headers(init.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(path, { ...init, headers });
  if (resp.status === 401 && !path.includes("/api/v1/auth/")) {
    useAuthStore.getState().logout();
  }
  if (!resp.ok) {
    let msg = `Request failed (${resp.status})`;
    try {
      const data = await resp.json();
      msg = data.detail || msg;
    } catch {
      // ignore parse failure
    }
    throw new ApiError(resp.status, msg);
  }
  return (await resp.json()) as T;
}

export function withAuthTokenUrl(path: string): string {
  const token = useAuthStore.getState().token;
  if (!token) return path;
  const sep = path.includes("?") ? "&" : "?";
  return `${path}${sep}token=${encodeURIComponent(token)}`;
}
