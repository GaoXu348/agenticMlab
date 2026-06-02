// Mirrors backend/app/engine/core/state.py to_dict() shape (camelCase on the wire).

export type AgentStatus =
  | "idle"
  | "moving"
  | "working"
  | "waiting"
  | "error"
  | "offline";

export type RoomStatus = "idle" | "active" | "busy" | "warning" | "offline";

export type TaskStatus = "pending" | "running" | "done" | "failed";

export interface TileCoord {
  x: number;
  y: number;
}

export interface PixelCoord {
  x: number;
  y: number;
}

export interface Position {
  tile: TileCoord;
  pixel: PixelCoord;
}

export interface AgentMovement {
  kind: "path";
  path: Position[];
  durationMs: number;
}

export interface Agent {
  id: string;
  name: string;
  role: string;
  status: AgentStatus;
  currentRoomId: string;
  progress: number;
  targetRoomId: string | null;
  currentTaskId: string | null;
  position: Position;
  targetPosition: Position | null;
  isMoving: boolean;
  carrying?: string | null;
}

export interface RoomBounds {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface RoomAnchor {
  x: number;
  y: number;
}

export interface Room {
  id: string;
  name: string;
  type: string;
  status: RoomStatus;
  agentIds: string[];
  bounds: RoomBounds;
  anchor: RoomAnchor;
  payload?: Record<string, unknown>;
}

export interface Task {
  id: string;
  title: string;
  type: string;
  status: TaskStatus;
  progress: number;
  ownerAgentId: string | null;
  roomId: string | null;
  startedAt: string | null;
  finishedAt: string | null;
}

export interface LogEntry {
  id: string;
  time: string;
  type: string;
  sourceId?: string | null;
  message: string;
  hearableBy?: string[] | null;
}

export interface WorldState {
  agents: Record<string, Agent>;
  rooms: Record<string, Room>;
  tasks: Record<string, Task>;
  logs: LogEntry[];
}

// Per-tick patches: each is a partial Entity tagged by id.
export type AgentPatch = { id: string; movement?: AgentMovement } & Partial<Agent>;
export type RoomPatch = { id: string } & Partial<Room>;
export type TaskPatch = { id: string } & Partial<Task>;
