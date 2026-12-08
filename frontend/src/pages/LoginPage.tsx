import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Lock, Shield } from "lucide-react";
import { apiFetch } from "../services/api";
import { useAuthStore } from "../stores/authStore";
import type { TokenResponse } from "../types/api";

export function LoginPage() {
  const setAuth = useAuthStore((s) => s.setAuth);
  const { data: statusData, isLoading } = useQuery({
    queryKey: ["auth-status"],
    queryFn: () => apiFetch<{ needs_setup: boolean }>("/api/v1/auth/status"),
  });

  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const needsSetup = statusData?.needs_setup ?? false;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const endpoint = needsSetup ? "/api/v1/auth/setup" : "/api/v1/auth/login";
      const payload = needsSetup ? { username, password, email: email || null } : { username, password };
      const res = await apiFetch<TokenResponse>(endpoint, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setAuth(res.access_token, res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#070b14] flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-[#0b1120] border border-slate-800 rounded-2xl p-7 shadow-2xl">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-11 h-11 rounded-xl bg-emerald-500/15 border border-emerald-500/40 flex items-center justify-center">
            <Shield className="w-6 h-6 text-emerald-400" />
          </div>
          <div>
            <h1 className="text-xl font-semibold text-white">HIK-AI</h1>
            <p className="text-xs text-slate-400">
              {isLoading
                ? "Checking system initialization..."
                : needsSetup
                  ? "Create initial local administrator account"
                  : "Sign in to Security Command Center"}
            </p>
          </div>
        </div>

        {error && (
          <div className="mb-4 p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">Username</label>
            <input
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-lg bg-slate-900 border border-slate-700 text-sm text-white focus:outline-none focus:border-emerald-500"
            />
          </div>

          {needsSetup && (
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">Email (Optional)</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="admin@local"
                className="w-full px-3.5 py-2.5 rounded-lg bg-slate-900 border border-slate-700 text-sm text-white focus:outline-none focus:border-emerald-500"
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">
              Password {needsSetup && "(min 8 characters)"}
            </label>
            <input
              type="password"
              required
              minLength={needsSetup ? 8 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-lg bg-slate-900 border border-slate-700 text-sm text-white focus:outline-none focus:border-emerald-500"
            />
          </div>

          <button
            type="submit"
            disabled={submitting || isLoading}
            className="w-full py-2.5 px-4 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-medium text-sm flex items-center justify-center gap-2 transition-colors"
          >
            <Lock className="w-4 h-4" />
            {submitting ? "Authenticating..." : needsSetup ? "Initialize Administrator" : "Sign In"}
          </button>
        </form>

        <p className="mt-5 text-[11px] text-slate-500 text-center">
          Argon2id authentication â€¢ Localhost bound â€¢ Camera secrets stored in Windows Credential Manager
        </p>
      </div>
    </div>
  );
}
