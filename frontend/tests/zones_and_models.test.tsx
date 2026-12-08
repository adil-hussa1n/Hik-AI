import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { ModelsPage } from "../src/pages/ModelsPage";
import { NotificationsPage } from "../src/pages/NotificationsPage";
import { ZonesPage } from "../src/pages/ZonesPage";

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Additional HIK-AI Pages", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.includes("/api/v1/models")) {
          return new Response(
            JSON.stringify({
              hardware: {
                torch_version: "2.5.1",
                openvino_available: true,
                openvino_devices: ["CPU", "GPU"],
                recommended_backend: "openvino",
                recommended_device: "intel:gpu",
              },
              loaded_runners: [],
              models: [
                {
                  id: 1,
                  name: "yolo26s",
                  family: "yolo26",
                  role: "primary",
                  license: "AGPL-3.0",
                  description: "Primary model",
                  is_active: true,
                },
              ],
            }),
            { status: 200 },
          );
        }
        return new Response(JSON.stringify([]), { status: 200 });
      }),
    );
  });

  it("renders ModelsPage with OpenVINO devices and active model", async () => {
    wrap(<ModelsPage />);
    expect(await screen.findByText(/AI Models & Hardware Benchmarks/i)).toBeInTheDocument();
    expect(await screen.findByText(/Active Production Model/i)).toBeInTheDocument();
  });

  it("renders NotificationsPage with Telegram channel form", async () => {
    wrap(<NotificationsPage />);
    expect(await screen.findByText(/Real-Time Notification Center/i)).toBeInTheDocument();
    expect(screen.getByText(/Telegram Chat ID/i)).toBeInTheDocument();
  });

  it("renders ZonesPage interactive editor header", async () => {
    wrap(<ZonesPage />);
    expect(await screen.findByText(/Interactive Detection Zone Editor/i)).toBeInTheDocument();
  });
});
