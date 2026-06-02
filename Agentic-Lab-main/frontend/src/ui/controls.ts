import type { HttpClient } from "../net/http";
import type { RunsStore } from "../store/RunsStore";
import type { WorldStore } from "../store/WorldStore";
import { renderAgentPanel } from "./agentpanel";
import { renderLogPanel } from "./logpanel";
import { renderPanelSystem } from "./panelsystem";
import { renderSidebar } from "./sidebar";
import { renderTopbar } from "./topbar";
import { renderTransport } from "./transport";

export interface ControlMounts {
  topbar: HTMLElement;
  transport: HTMLElement;
  sidebar: HTMLElement;
  rightpanel: HTMLElement;
}

export function wireControls(
  mounts: ControlMounts,
  worldStore: WorldStore,
  runsStore: RunsStore,
  _http: HttpClient,
): void {
  const topbar = renderTopbar(mounts.topbar, worldStore, runsStore);
  const transport = renderTransport(mounts.transport, worldStore);
  renderSidebar(mounts.sidebar, runsStore);

  renderPanelSystem(mounts.rightpanel, worldStore, [
    {
      id: "logs",
      label: "日志",
      render: (container, store) => renderLogPanel(container, store),
    },
    {
      id: "agent",
      label: "Agent 详情",
      requiresAgent: true,
      render: (container, store) => renderAgentPanel(container, store, runsStore),
    },
  ]);

  worldStore.on("connectionStatus", (s) => topbar.setConnectionStatus(s));
  worldStore.on("runtimeStatus", (s) => topbar.setRuntimeStatus(s));
  worldStore.on("tickInterval", (ms) => topbar.setTickIntervalMs(ms));
  worldStore.on("transport", (t) => transport.update(t));

  installKeyboardShortcuts(worldStore);
}

function installKeyboardShortcuts(store: WorldStore): void {
  document.addEventListener("keydown", (e) => {
    const target = e.target as HTMLElement | null;
    if (target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA")) {
      return;
    }
    switch (e.key) {
      case " ":
        e.preventDefault();
        store.toggleAutoPlay();
        break;
      case "ArrowLeft":
        e.preventDefault();
        store.stepBackward();
        break;
      case "ArrowRight":
        e.preventDefault();
        store.stepForward();
        break;
      case "Home":
        e.preventDefault();
        store.jumpToStart();
        break;
      case "End":
        e.preventDefault();
        store.jumpToLatest();
        break;
    }
  });
}
