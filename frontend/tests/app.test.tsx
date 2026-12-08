import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import App from "../src/App";
import { CamerasPage } from "../src/pages/CamerasPage";
import { EventsPage } from "../src/pages/EventsPage";
import { LiveMonitoringPage } from "../src/pages/LiveMonitoringPage";
import { useAuthStore } from "../src/stores/authStore";

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("HIK-AI Frontend", () => {
  beforeEach(() => {
    useAuthStore.getState().logout();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.includes("/api/v1/auth/status")) {
          return new Response(JSON.stringify({ needs_setup: true }), { status: 200 });
        }
        return new Response(JSON.stringify([]), { status: 200 });
      }),
    );
  });

  it("renders initial admin setup / login view when unauthenticated", async () => {
    render(<App />);
    expect(await screen.findByText(/HIK-AI/i)).toBeInTheDocument();
  });

  it("renders Cameras management and Add Camera button", async () => {
    wrap(<CamerasPage />);
    expect(await screen.findByText(/Camera Management/i)).toBeInTheDocument();
    expect(screen.getByText(/Add Camera/i)).toBeInTheDocument();
  });

  it("renders Security Events filters", async () => {
    wrap(<EventsPage />);
    expect(await screen.findByText(/Security Events & Evidence Timeline/i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/Search events/i)).toBeInTheDocument();
  });

  it("requests the main stream in the grid and switches it between cameras", async () => {
    const cameras = ["Front Gate", "Rear Gate"].map((name, i) => ({
      id: i + 1, name, is_enabled: true, status: "online",
    }));
    vi.stubGlobal("fetch", async (url: string) =>
      new Response(JSON.stringify(url.endsWith("/cameras") ? cameras : [])));
    wrap(<LiveMonitoringPage />);
    expect(await screen.findByAltText("Front Gate")).toHaveAttribute("src", "/api/v1/streams/1/main/mjpeg");
    fireEvent.change(screen.getByLabelText("Video source for Rear Gate"), { target: { value: "main" } });
    expect(screen.getByAltText("Rear Gate")).toHaveAttribute("src", "/api/v1/streams/2/main/mjpeg");
    expect(screen.getByAltText("Front Gate")).toHaveAttribute("src", "/api/v1/streams/1/mjpeg");
  });
});
