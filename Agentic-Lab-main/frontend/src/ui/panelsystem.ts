import type { WorldStore } from "../store/WorldStore";

export interface PanelDef {
  id: string;
  label: string;
  requiresAgent?: boolean;
  render(container: HTMLElement, store: WorldStore): void;
}

export interface PanelSystemHandles {
  activateTab(id: string): void;
}

export function renderPanelSystem(
  host: HTMLElement,
  store: WorldStore,
  panels: PanelDef[],
): PanelSystemHandles {
  host.innerHTML = "";

  const tabBar = document.createElement("div");
  tabBar.className = "panel-tabs";

  const contentArea = document.createElement("div");
  contentArea.className = "panel-content";

  host.append(tabBar, contentArea);

  const tabButtons = new Map<string, HTMLButtonElement>();
  const tabContainers = new Map<string, HTMLElement>();
  let activeTabId: string | null = null;

  for (const panel of panels) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "panel-tab";
    btn.textContent = panel.label;
    if (panel.requiresAgent && store.selectedAgentId === null) {
      btn.classList.add("panel-tab--disabled");
    }
    tabBar.appendChild(btn);
    tabButtons.set(panel.id, btn);

    const container = document.createElement("div");
    container.className = "panel-tab-content";
    container.style.display = "none";
    contentArea.appendChild(container);
    tabContainers.set(panel.id, container);

    panel.render(container, store);

    btn.addEventListener("click", () => {
      if (panel.requiresAgent && store.selectedAgentId === null) return;
      activateTab(panel.id);
    });
  }

  function activateTab(id: string): void {
    if (activeTabId === id) return;
    activeTabId = id;
    for (const [pid, btn] of tabButtons) {
      btn.classList.toggle("panel-tab--active", pid === id);
    }
    for (const [pid, ctr] of tabContainers) {
      ctr.style.display = pid === id ? "flex" : "none";
    }
  }

  store.on("agentSelected", (agentId) => {
    for (const panel of panels) {
      if (panel.requiresAgent) {
        const btn = tabButtons.get(panel.id)!;
        btn.classList.toggle("panel-tab--disabled", agentId === null);
      }
    }
    if (agentId !== null) {
      const agentPanel = panels.find((p) => p.requiresAgent);
      if (agentPanel) {
        activateTab(agentPanel.id);
      }
    }
  });

  if (panels.length > 0) {
    activateTab(panels[0]!.id);
  }

  return { activateTab };
}
