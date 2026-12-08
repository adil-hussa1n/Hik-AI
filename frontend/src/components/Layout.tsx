import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  Bell,
  Camera,
  Cpu,
  Database,
  Eye,
  GraduationCap,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  Radar,
  Settings,
  Shield,
  Sliders,
  X,
} from "lucide-react";
import { useAuthStore } from "../stores/authStore";
import { useLiveStore } from "../stores/liveStore";
import { useLiveSocket } from "../hooks/useLiveSocket";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/live", label: "Live Monitoring", icon: Eye },
  { to: "/cameras", label: "Cameras", icon: Camera },
  { to: "/zones", label: "Detection Zones", icon: Radar },
  { to: "/events", label: "Security Events", icon: AlertTriangle },
  { to: "/notifications", label: "Notifications", icon: Bell },
  { to: "/models", label: "AI Models", icon: Cpu },
  { to: "/datasets", label: "Dataset Management", icon: Database },
  { to: "/training", label: "Training", icon: GraduationCap },
  { to: "/evaluation", label: "Model Evaluation", icon: Sliders },
  { to: "/health", label: "System Health", icon: Activity },
  { to: "/security", label: "Security", icon: Lock },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Layout() {
  useLiveSocket();
  const [mobileOpen, setMobileOpen] = useState(false);
  const user = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);
  const wsConnected = useLiveStore((s) => s.connected);
  const recentAlerts = useLiveStore((s) => s.recentAlerts);

  return (
    <div className="h-screen overflow-hidden flex bg-black text-zinc-100">
      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 h-screen bg-[#09090b] border-r border-zinc-800/80 transform transition-transform duration-200 lg:static lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        } flex flex-col shrink-0`}
      >
        <div className="h-16 px-5 flex items-center justify-between border-b border-slate-800/80">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-emerald-500/15 border border-emerald-500/40 flex items-center justify-center">
              <Shield className="w-4 h-4 text-emerald-400" />
            </div>
            <div>
              <div className="font-semibold tracking-tight text-sm text-white">HIK-AI</div>
              <div className="text-[11px] text-slate-400">Local Security Command</div>
            </div>
          </div>
          <button onClick={() => setMobileOpen(false)} className="lg:hidden text-slate-400 hover:text-white">
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                    : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 border border-transparent"
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="p-3 border-t border-slate-800/80 space-y-2">
          <div className="flex items-center justify-between px-2 py-1.5 rounded-md bg-slate-900/80 text-xs">
            <span className="text-slate-400">Live Telemetry</span>
            <span className={`flex items-center gap-1.5 font-medium ${wsConnected ? "text-emerald-400" : "text-amber-400"}`}>
              <span className={`w-2 h-2 rounded-full ${wsConnected ? "bg-emerald-400 animate-pulse" : "bg-amber-400"}`} />
              {wsConnected ? "Connected" : "Reconnecting"}
            </span>
          </div>
          <div className="flex items-center justify-between px-2 py-1 text-xs text-slate-400">
            <span>
              {user?.username} ({user?.role})
            </span>
            <button onClick={logout} title="Sign Out" className="text-slate-400 hover:text-rose-400 p-1">
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main content */}
      <div className="flex-1 flex flex-col min-w-0 h-screen overflow-hidden">
        <header className="h-14 shrink-0 border-b border-zinc-800/80 bg-[#09090b]/80 backdrop-blur px-4 lg:px-6 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button onClick={() => setMobileOpen(true)} className="lg:hidden text-slate-300 hover:text-white">
              <Menu className="w-5 h-5" />
            </button>
            <span className="text-xs text-slate-400 hidden sm:inline">
              Local-First Hikvision AI Surveillance â€¢ Asia/Dhaka
            </span>
          </div>
          {recentAlerts.length > 0 && (
            <div className="flex items-center gap-2 text-xs bg-rose-500/10 border border-rose-500/30 text-rose-300 px-3 py-1 rounded-full">
              <AlertTriangle className="w-3.5 h-3.5" />
              <span>
                Latest: {recentAlerts[0].event_type.replace("_", " ")} on {recentAlerts[0].camera_name} (
                {Math.round(recentAlerts[0].confidence * 100)}%)
              </span>
            </div>
          )}
        </header>

        <main className="flex-1 p-4 lg:p-6 overflow-y-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
