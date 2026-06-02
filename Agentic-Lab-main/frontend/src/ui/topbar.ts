import type { RunsStore, SelectionState } from "../store/RunsStore";
import type {
  ConnectionStatus,
  RuntimeStatus,
  WorldStore,
} from "../store/WorldStore";

export interface TopbarHandles {
  setConnectionStatus(s: ConnectionStatus): void;
  setRuntimeStatus(s: RuntimeStatus): void;
  setTickIntervalMs(ms: number): void;
  refreshControlState(): void;
}

const CONNECTION_LABELS: Record<ConnectionStatus, string> = {
  connecting: "连接中",
  open: "已连接",
  reconnecting: "重连中",
  closed: "未连接",
  preview: "预览模式",
};

export function renderTopbar(
  host: HTMLElement,
  worldStore: WorldStore,
  runsStore: RunsStore,
): TopbarHandles {
  host.innerHTML = "";
  host.classList.add("topbar");

  const brand = document.createElement("div");
  brand.className = "topbar-brand";
  const brandMark = document.createElement("span");
  brandMark.className = "topbar-brand-mark";
  brandMark.textContent = "AL";
  const brandText = document.createElement("span");
  brandText.className = "topbar-brand-text";
  brandText.textContent = "Agentic Lab";
  brand.append(brandMark, brandText);

  const conn = document.createElement("span");
  conn.className = "topbar-conn";
  const dot = document.createElement("span");
  dot.className = "dot";
  const connText = document.createElement("span");
  conn.append(dot, connText);

  const runPill = document.createElement("span");
  runPill.className = "topbar-runpill topbar-runpill--empty";
  runPill.textContent = "未选中 run";

  const runtime = document.createElement("span");
  runtime.className = "topbar-runtime";
  const runtimeLabel = document.createElement("span");
  runtimeLabel.textContent = "运行";
  runtimeLabel.style.color = "var(--muted)";
  const runtimeBadge = document.createElement("span");
  runtimeBadge.className = "badge";
  runtime.append(runtimeLabel, runtimeBadge);

  const statusGroup = document.createElement("div");
  statusGroup.className = "topbar-status";
  statusGroup.append(conn, runPill, runtime);

  host.append(brand, statusGroup);

  function setConnectionStatus(s: ConnectionStatus): void {
    dot.className = `dot dot--${s}`;
    connText.textContent = CONNECTION_LABELS[s];
  }

  function setRuntimeStatus(s: RuntimeStatus): void {
    const labels: Record<RuntimeStatus, string> = {
      running: "running",
      paused: "paused",
      unknown: "—",
    };
    runtimeBadge.textContent = labels[s];
    runtimeBadge.className = "badge";
    if (s === "running") runtimeBadge.classList.add("badge--running");
    if (s === "paused") runtimeBadge.classList.add("badge--paused");
    refreshControlState();
  }

  function setTickIntervalMs(ms: number): void {
    void ms;
  }

  function refreshControlState(): void {
    // Reserved for future run-level actions in the top bar.
  }

  function refreshRunPill(sel: SelectionState): void {
    if (!sel.runId) {
      runPill.classList.add("topbar-runpill--empty");
      runPill.textContent = "未选中 run";
      runPill.title = "";
      return;
    }
    runPill.classList.remove("topbar-runpill--empty");
    const run = runsStore.getSelectedRun();
    const display = run?.label || sel.runId;
    const modeTag = sel.mode === "preview" ? " · preview" : "";
    runPill.textContent = display + modeTag;
    runPill.title = sel.runId;
  }

  runsStore.on("runsList", () => refreshControlState());
  runsStore.on("selection", (sel) => {
    refreshRunPill(sel);
    refreshControlState();
  });

  setConnectionStatus(worldStore.connectionStatus);
  setRuntimeStatus(worldStore.runtimeStatus);
  refreshRunPill({ runId: runsStore.selectedRunId, mode: runsStore.selectedMode });
  refreshControlState();

  return { setConnectionStatus, setRuntimeStatus, setTickIntervalMs, refreshControlState };
}
