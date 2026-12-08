import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { CamerasPage } from "./pages/CamerasPage";
import { DatasetsPage } from "./pages/DatasetsPage";
import { EventsPage } from "./pages/EventsPage";
import { LiveMonitoringPage } from "./pages/LiveMonitoringPage";
import { LoginPage } from "./pages/LoginPage";
import { ModelsPage } from "./pages/ModelsPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import {
  EvaluationPage,
  SecurityPage,
  SettingsPage,
  SystemHealthPage,
  TrainingPage,
} from "./pages/OperationsPages";
import { OverviewPage } from "./pages/OverviewPage";
import { ZonesPage } from "./pages/ZonesPage";
import { useAuthStore } from "./stores/authStore";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export function AppRoutes() {
  const token = useAuthStore((s) => s.token);
  if (!token) {
    return <LoginPage />;
  }

  return (
    <Routes>
      <Route path="/" element={<Layout />}>
        <Route index element={<OverviewPage />} />
        <Route path="live" element={<LiveMonitoringPage />} />
        <Route path="cameras" element={<CamerasPage />} />
        <Route path="zones" element={<ZonesPage />} />
        <Route path="events" element={<EventsPage />} />
        <Route path="notifications" element={<NotificationsPage />} />
        <Route path="models" element={<ModelsPage />} />
        <Route path="datasets" element={<DatasetsPage />} />
        <Route path="training" element={<TrainingPage />} />
        <Route path="evaluation" element={<EvaluationPage />} />
        <Route path="health" element={<SystemHealthPage />} />
        <Route path="security" element={<SecurityPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </QueryClientProvider>
  );
}
