import { VISIBLE_LOG_CAP } from "../config/world";
import type { AgentDisplayProfile } from "../domain/runs";
import type { Agent, LogEntry, WorldState } from "../domain/types";
import { formatTime, shortType } from "../shared/format";
import { spriteUrlForAgent } from "../shared/sprites";
import type { RunsStore } from "../store/RunsStore";
import type { WorldStore } from "../store/WorldStore";

const FALLBACK_PROFILE: AgentDisplayProfile = {
  title: "Agent",
  description: "",
  interests: [],
};

export function renderAgentPanel(
  host: HTMLElement,
  store: WorldStore,
  runsStore: RunsStore,
): void {
  const profile = document.createElement("div");
  profile.className = "agent-profile";

  const portrait = document.createElement("div");
  portrait.className = "agent-portrait";
  const portraitSprite = document.createElement("div");
  portraitSprite.className = "agent-portrait-sprite";
  const portraitImg = document.createElement("img");
  portraitImg.className = "agent-portrait-sheet";
  portraitImg.alt = "";
  portraitSprite.append(portraitImg);
  portrait.append(portraitSprite);

  const info = document.createElement("div");
  info.className = "agent-info";
  const headerTitle = document.createElement("div");
  headerTitle.className = "agent-panel-title";
  const headerMeta = document.createElement("div");
  headerMeta.className = "agent-panel-meta";
  const statGrid = document.createElement("div");
  statGrid.className = "agent-stat-grid";
  info.append(headerTitle, headerMeta, statGrid);

  profile.append(portrait, info);

  const emptyState = document.createElement("div");
  emptyState.className = "agent-panel-empty";
  emptyState.textContent = "点击场景中的 Agent 查看对话历史";

  const chat = document.createElement("div");
  chat.className = "agent-chat";

  host.append(profile, emptyState, chat);

  let currentAgentId: string | null = null;

  function rebuild(world: WorldState): void {
    if (!currentAgentId) {
      chat.innerHTML = "";
      chat.style.display = "none";
      emptyState.style.display = "block";
      profile.classList.add("agent-profile--empty");
      headerTitle.textContent = "选择一个 Agent";
      headerMeta.textContent = "点击地图中的角色查看对话与动作";
      portraitImg.removeAttribute("src");
      statGrid.innerHTML = "";
      return;
    }
    emptyState.style.display = "none";
    chat.style.display = "flex";
    chat.innerHTML = "";

    const agent = world.agents[currentAgentId];
    renderProfile(agent, currentAgentId);

    const relevant = filterAgentLogs(world.logs, currentAgentId);
    const recent = relevant.slice(-VISIBLE_LOG_CAP);
    for (const entry of recent) {
      chat.appendChild(buildChatBubble(entry, currentAgentId));
    }
    chat.scrollTop = chat.scrollHeight;
  }

  function appendNewLogs(logs: LogEntry[]): void {
    if (!currentAgentId) return;
    const relevant = filterAgentLogs(logs, currentAgentId);
    if (relevant.length === 0) return;

    // Update header with latest agent state
    const agent = store.world.agents[currentAgentId];
    if (agent) {
      renderProfile(agent, currentAgentId);
    }

    for (const entry of relevant) {
      chat.appendChild(buildChatBubble(entry, currentAgentId));
    }
    const nearBottom =
      chat.scrollHeight - chat.scrollTop - chat.clientHeight < 80;
    if (nearBottom) {
      chat.scrollTop = chat.scrollHeight;
    }
  }

  store.on("agentSelected", (agentId) => {
    currentAgentId = agentId;
    rebuild(store.world);
  });

  store.on("displaySnapshot", (world) => rebuild(world));
  store.on("displayFrame", (frame) => {
    if (frame.logs.length > 0) appendNewLogs(frame.logs);
  });

  headerTitle.textContent = "选择一个 Agent";
  headerMeta.textContent = "点击地图中的角色查看对话与动作";

  function renderProfile(agent: Agent | undefined, fallbackId: string): void {
    profile.classList.remove("agent-profile--empty");
    statGrid.innerHTML = "";
    if (!agent) {
      headerTitle.textContent = fallbackId;
      headerMeta.textContent = "";
      portraitImg.removeAttribute("src");
      return;
    }
    headerTitle.textContent = agent.name;
    const displayProfile = displayProfileForAgent(agent, runsStore);
    headerMeta.textContent = displayProfile.title;
    const scenario = runsStore.getScenario(runsStore.getSelectedRun()?.scenarioId);
    portraitImg.src = spriteUrlForAgent(agent, scenario);
    statGrid.append(...profileStatsForAgent(agent, displayProfile));
  }
}

function displayProfileForAgent(
  agent: Agent,
  runsStore: RunsStore,
): AgentDisplayProfile {
  const run = runsStore.getSelectedRun();
  if (run) {
    const profile = runsStore.getAgentDisplayProfile(run.scenarioId, agent.id.toLowerCase());
    if (profile) return profile;
  }
  return FALLBACK_PROFILE;
}

function profileStatsForAgent(
  agent: Agent,
  profile: AgentDisplayProfile,
): HTMLElement[] {
  const stats = [
    stat("状态", agent.status),
    stat("地点", `(${agent.position.tile.x}, ${agent.position.tile.y})`),
    stat("设定", profile.description),
  ];
  if (profile.interests.length > 0) {
    stats.push(stat("兴趣", profile.interests.join(" / ")));
  }
  if (agent.carrying) {
    stats.push(stat("携带", agent.carrying));
  }
  if (agent.targetRoomId) {
    stats.push(stat("目标", agent.targetRoomId));
  }
  return stats;
}

function stat(label: string, value: string): HTMLElement {
  const item = document.createElement("div");
  item.className = "agent-stat";
  const k = document.createElement("span");
  k.className = "agent-stat-label";
  k.textContent = label;
  const v = document.createElement("span");
  v.className = "agent-stat-value";
  v.textContent = value;
  item.append(k, v);
  return item;
}


function filterAgentLogs(
  logs: LogEntry[],
  agentId: string,
): LogEntry[] {
  return logs.filter((log) => {
    if (log.type !== "agent.message") return false;
    if (log.sourceId === agentId) return true;

    if (log.hearableBy) {
      return log.hearableBy.includes(agentId);
    }

    return false;
  });
}

function buildChatBubble(
  entry: LogEntry,
  selectedAgentId: string,
): HTMLElement {
  const isSent = entry.sourceId === selectedAgentId;

  const wrapper = document.createElement("div");
  wrapper.className = `chat-bubble ${isSent ? "chat-bubble--sent" : "chat-bubble--received"}`;

  const meta = document.createElement("div");
  meta.className = "chat-bubble-meta";

  const time = document.createElement("span");
  time.className = "chat-bubble-time";
  time.textContent = formatTime(entry.time);

  const source = document.createElement("span");
  source.className = "chat-bubble-source";
  source.textContent = isSent ? "" : (entry.sourceId ?? "system");

  const typeClass = entry.type === "agent.message" ? "message" : entry.type === "intent.rejected" ? "rejected" : "action";
  const typeBadge = document.createElement("span");
  typeBadge.className = `chat-bubble-type chat-bubble-type--${typeClass}`;
  typeBadge.textContent = shortType(entry.type);

  meta.append(time, source, typeBadge);

  const body = document.createElement("div");
  body.className = "chat-bubble-body";
  body.textContent = extractContent(entry);

  wrapper.append(meta, body);
  return wrapper;
}

function extractContent(entry: LogEntry): string {
  if (entry.type === "agent.message") {
    const match = entry.message.match(/→\s*[^:]+:\s*(.+)$/);
    return match?.[1] ?? entry.message;
  }
  return entry.message;
}


