import { VISIBLE_LOG_CAP } from "../config/world";
import type { LogEntry, WorldState } from "../domain/types";
import { formatTime, shortType, logCssClass } from "../shared/format";
import type { WorldStore } from "../store/WorldStore";

export function renderLogPanel(host: HTMLElement, store: WorldStore): void {
  const list = document.createElement("ul");
  list.className = "logs-list";
  host.appendChild(list);

  function rebuild(world: WorldState): void {
    list.innerHTML = "";
    const recent = world.logs.slice(-VISIBLE_LOG_CAP);
    for (let i = recent.length - 1; i >= 0; i--) {
      list.appendChild(buildLi(recent[i]!));
    }
  }

  function prepend(entries: LogEntry[]): void {
    for (const entry of entries) {
      list.insertBefore(buildLi(entry), list.firstChild);
    }
    while (list.childElementCount > VISIBLE_LOG_CAP) {
      list.removeChild(list.lastChild!);
    }
  }

  // Display channel: logs follow the displayed position in both live and
  // playback modes. displaySnapshot fires on seek/rebuild, displayFrame on
  // each forward step.
  store.on("displaySnapshot", (world) => rebuild(world));
  store.on("displayFrame", (frame) => {
    if (frame.logs.length > 0) prepend(frame.logs);
  });
}

function buildLi(entry: LogEntry): HTMLLIElement {
  const li = document.createElement("li");
  li.className = `log-line ${logCssClass(entry.type)}`;
  li.title = entry.time;

  const time = document.createElement("span");
  time.className = "log-time";
  time.textContent = formatTime(entry.time);

  const type = document.createElement("span");
  type.className = "log-type";
  type.textContent = shortType(entry.type);

  const msg = document.createElement("span");
  msg.className = "log-message";
  msg.textContent = entry.message;

  li.append(time, type, msg);
  return li;
}
