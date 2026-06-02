import type { HttpClient } from "../net/http";
import type { RunsApi } from "../net/runs";
import { WsClient } from "../net/ws";
import type { RunsStore } from "../store/RunsStore";
import type { ConnectionStatus, WorldStore } from "../store/WorldStore";

export interface RunControllerDeps {
  runsStore: RunsStore;
  worldStore: WorldStore;
  http: HttpClient;
  runsApi: RunsApi;
  wsBaseUrl: string;
}

export class RunController {
  private ws: WsClient | null = null;

  constructor(private deps: RunControllerDeps) {
    deps.runsStore.on("selection", (sel) => {
      void this.handleSelection(sel.runId, sel.mode);
    });
  }

  private async handleSelection(
    runId: string | null,
    mode: "active" | "preview" | null,
  ): Promise<void> {
    this.tearDown();
    const selectedRun = runId ? this.deps.runsStore.runs.find((r) => r.runId === runId) : null;
    const scenario = selectedRun
      ? this.deps.runsStore.getScenario(selectedRun.scenarioId)
      : null;
    this.deps.worldStore.setMapKind(
      (scenario?.mapKind ?? "programmatic") as "programmatic" | "scitown",
    );
    this.deps.worldStore.reset();
    this.deps.worldStore.scenarioId = selectedRun?.scenarioId ?? null;

    if (runId === null || mode === null) return;

    if (mode === "active") {
      this.startActive(runId);
    } else {
      await this.startPreview(runId);
    }
  }

  private startActive(runId: string): void {
    this.deps.worldStore.previewMode = false;
    const onStatus = (s: ConnectionStatus) =>
      this.deps.worldStore.setConnectionStatus(s);
    const onUnknownRun = () => {
      console.warn("[controller] backend reports unknown_run for", runId);
      this.deps.runsStore.clearSelection();
      void this.deps.runsStore.loadAll();
    };

    this.ws = new WsClient({
      url: this.deps.wsBaseUrl,
      runId,
      onStatus,
      onUnknownRun,
    });
    this.ws.onMessage((msg) => {
      switch (msg.type) {
        case "snapshot":
          this.deps.worldStore.applyLiveSnapshot(msg.payload);
          break;
        case "frame":
          this.deps.worldStore.applyLiveFrame(msg.payload);
          break;
        case "error":
          console.warn("[ws] server error:", msg.reason);
          break;
      }
    });
    this.ws.connect();

    // Seed runtimeStatus from the run's persisted state.
    this.deps.runsApi
      .get(runId)
      .then((run) => {
        if (run.status === "running") this.deps.worldStore.setRuntimeStatus("running");
        else if (run.status === "paused") this.deps.worldStore.setRuntimeStatus("paused");
        else this.deps.worldStore.setRuntimeStatus("unknown");
      })
      .catch((err) => console.warn("[controller] getRun failed:", err));
  }

  private async startPreview(runId: string): Promise<void> {
    this.deps.worldStore.previewMode = true;
    this.deps.worldStore.setConnectionStatus("preview");
    this.deps.worldStore.setRuntimeStatus("unknown");

    try {
      // Load initial snapshot (frame 0) as baseline so replay starts from
      // the correct initial positions.
      const snap = await this.deps.http.snapshot(runId, "initial");
      const latestSnap = await this.deps.http.snapshot(runId, "latest");
      const lastFrame = latestSnap.frameId;
      const framesRes = await this.deps.http.frames({
        runId,
        fromFrame: 0,
        toFrame: lastFrame + 100_000,
      });
      this.deps.worldStore.applyPreviewBuffer(snap, framesRes.frames);
    } catch (err) {
      console.error("[controller] preview load failed:", err);
    }
  }

  private tearDown(): void {
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }
}
