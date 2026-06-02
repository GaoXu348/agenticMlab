import type {
  AgentPatch,
  LogEntry,
  RoomPatch,
  TaskPatch,
  WorldState,
} from "./types";

export interface SnapshotPayload {
  snapshotId: string;
  frameId: number;
  timestamp: string;
  branchId: string;
  world: WorldState;
}

export interface WorldFrame {
  frameId: number;
  timestamp: string;
  branchId: string;
  agents: AgentPatch[];
  rooms: RoomPatch[];
  tasks: TaskPatch[];
  logs: LogEntry[];
}

export type WsMessage =
  | { type: "snapshot"; payload: SnapshotPayload }
  | { type: "frame"; payload: WorldFrame }
  | { type: "pong" }
  | { type: "error"; reason: string };
