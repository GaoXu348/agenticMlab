export type RunStatus =
  | "pending"
  | "running"
  | "paused"
  | "finished"
  | "failed"
  | "interrupted";

export const TERMINAL_STATUSES: ReadonlySet<RunStatus> = new Set([
  "finished",
  "failed",
  "interrupted",
]);

export interface Run {
  runId: string;
  scenarioId: string;
  label: string | null;
  status: RunStatus;
  createdAt: string | null;
  finishedAt: string | null;
  frameCount: number;
  lastFrameId: number;
}

export interface AgentDisplayProfile {
  title: string;
  description: string;
  interests: string[];
  traits?: Record<string, number>;
  spriteKey?: string;
}

export interface ScenarioEntry {
  id: string;
  label: string;
  mapKind: string;
  defaultTask: string | null;
  carryingColors: Record<string, string>;
  agentProfiles: Record<string, AgentDisplayProfile>;
}

export function isTerminal(s: RunStatus): boolean {
  return TERMINAL_STATUSES.has(s);
}

export function isLive(s: RunStatus): boolean {
  return s === "running" || s === "paused";
}
