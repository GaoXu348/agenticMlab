import { DEFAULT_TICK_INTERVAL_MS, LOG_CAP } from "../config/world";
import type { SnapshotPayload, WorldFrame } from "../domain/frames";
import type {
  Agent,
  AgentPatch,
  Room,
  RoomPatch,
  Task,
  TaskPatch,
  WorldState,
} from "../domain/types";
import { EventEmitter } from "./EventEmitter";

export type ConnectionStatus =
  | "connecting"
  | "open"
  | "reconnecting"
  | "closed"
  | "preview";

export type RuntimeStatus = "running" | "paused" | "unknown";
export type PlaybackMode = "live" | "paused";

export interface TransportState {
  mode: PlaybackMode;
  playing: boolean;
  displayedFrameIdx: number; // -1 = at baseline (no frames applied yet)
  bufferLength: number;
  baselineFrameId: number;
  displayedFrameId: number;
  latestFrameId: number;
}

interface StoreEvents extends Record<string, unknown> {
  // Live channel — what the WS just delivered. Used by the log panel and
  // anything that wants the authoritative latest state.
  liveSnapshot: WorldState;
  liveFrame: WorldFrame;
  // Display channel — what the Phaser scene should render. May lag behind
  // live when the user is scrubbing through history.
  displaySnapshot: WorldState;
  displayFrame: WorldFrame;
  // Other UI signals
  tickInterval: number;
  runtimeStatus: RuntimeStatus;
  connectionStatus: ConnectionStatus;
  transport: TransportState;
  agentSelected: string | null;
  mapKind: MapKind;
}

export type MapKind = "programmatic" | "scitown";

function emptyWorld(): WorldState {
  return { agents: {}, rooms: {}, tasks: {}, logs: [] };
}

function cloneJson<T>(v: T): T {
  return JSON.parse(JSON.stringify(v));
}

export class WorldStore extends EventEmitter<StoreEvents> {
  // Live state — always reflects the WS truth.
  liveWorld: WorldState = emptyWorld();
  framesBuffer: WorldFrame[] = [];
  baseline: SnapshotPayload | null = null;
  latestFrameId = 0;

  // Display state — what the scene is currently rendering. In live mode
  // this aliases the live state; in paused mode it can lag behind.
  world: WorldState = emptyWorld();
  displayedFrameIdx = -1; // -1 means "at baseline, no frames applied"

  // Transport
  mode: PlaybackMode = "live";
  playing = false;
  private playTimer: number | null = null;

  // Other (unchanged from previous version)
  branchId = "main";
  lastTimestamp = "";
  tickIntervalMs = DEFAULT_TICK_INTERVAL_MS;
  runtimeStatus: RuntimeStatus = "unknown";
  connectionStatus: ConnectionStatus = "closed";
  hasSnapshot = false;
  previewMode = false;

  // Agent selection
  selectedAgentId: string | null = null;
  mapKind: MapKind = "programmatic";
  scenarioId: string | null = null;

  // ── Lifecycle ────────────────────────────────────────────────────────────

  reset(): void {
    this.stopAutoPlay();
    this.liveWorld = emptyWorld();
    this.world = emptyWorld();
    this.framesBuffer = [];
    this.baseline = null;
    this.displayedFrameIdx = -1;
    this.latestFrameId = 0;
    this.branchId = "";
    this.lastTimestamp = "";
    this.hasSnapshot = false;
    this.previewMode = false;
    this.mode = "live";
    this.runtimeStatus = "unknown";
    this.selectedAgentId = null;
    this.scenarioId = null;
    this.emit("agentSelected", null);
    this.emit("liveSnapshot", this.liveWorld);
    this.emit("displaySnapshot", this.world);
    this.emit("runtimeStatus", "unknown");
    this.emitTransport();
  }

  setMapKind(kind: MapKind): void {
    if (this.mapKind === kind) return;
    this.mapKind = kind;
    this.emit("mapKind", kind);
  }

  // ── WS ingress ────────────────────────────────────────────────────────────

  applyLiveSnapshot(snap: SnapshotPayload): void {
    if (this.previewMode) {
      console.warn("[store] applyLiveSnapshot ignored in preview mode");
      return;
    }
    const trimmed: SnapshotPayload = {
      ...snap,
      world: trimLogs(cloneJson(snap.world)),
    };
    this.liveWorld = cloneJson(trimmed.world);
    this.world = cloneJson(trimmed.world);
    this.baseline = trimmed;
    this.framesBuffer = [];
    this.displayedFrameIdx = -1;
    this.latestFrameId = trimmed.frameId;
    this.branchId = trimmed.branchId;
    this.lastTimestamp = trimmed.timestamp;
    this.hasSnapshot = true;
    this.stopAutoPlay();
    this.mode = "live";

    this.emit("liveSnapshot", this.liveWorld);
    this.emit("displaySnapshot", this.world);
    this.emitTransport();
  }

  applyLiveFrame(frame: WorldFrame): void {
    if (this.previewMode) {
      console.warn("[store] applyLiveFrame ignored in preview mode");
      return;
    }
    if (!this.hasSnapshot) {
      // Drop frames until snapshot arrives — server resends one on each connect.
      return;
    }
    this.framesBuffer.push(frame);
    this.latestFrameId = frame.frameId;
    applyFrameToWorld(this.liveWorld, frame);
    this.emit("liveFrame", frame);

    if (this.mode === "live") {
      applyFrameToWorld(this.world, frame);
      this.displayedFrameIdx = this.framesBuffer.length - 1;
      this.emit("displayFrame", frame);
    }
    this.emitTransport();
  }

  /**
   * Load a finished run for read-only preview: snapshot becomes the baseline,
   * frames fill the buffer, ``liveWorld`` reflects the end-of-run state, but
   * the displayed scene starts at the baseline so the user can scrub forward.
   */
  applyPreviewBuffer(snap: SnapshotPayload, frames: WorldFrame[]): void {
    this.stopAutoPlay();
    this.previewMode = true;

    const trimmed: SnapshotPayload = {
      ...snap,
      world: trimLogs(cloneJson(snap.world)),
    };
    this.baseline = trimmed;
    this.world = cloneJson(trimmed.world);
    this.liveWorld = cloneJson(trimmed.world);
    for (const f of frames) {
      applyFrameToWorld(this.liveWorld, f);
    }
    this.framesBuffer = frames.slice();
    this.displayedFrameIdx = -1;
    this.latestFrameId =
      frames.length > 0 ? frames[frames.length - 1]!.frameId : trimmed.frameId;
    this.branchId = trimmed.branchId;
    this.lastTimestamp = trimmed.timestamp;
    this.hasSnapshot = true;
    this.mode = "paused";

    // Emit live channel last so the log panel sees the full event history.
    this.emit("liveSnapshot", this.liveWorld);
    this.emit("displaySnapshot", this.world);
    this.emitTransport();
  }

  // ── Transport API ────────────────────────────────────────────────────────

  enterPlayback(): void {
    if (this.mode === "paused") return;
    this.mode = "paused";
    this.emitTransport();
  }

  enterLive(): void {
    this.stopAutoPlay();
    if (this.previewMode) {
      // No live channel exists in preview; behave as "jump to last frame".
      this.seekTo(this.framesBuffer.length - 1);
      return;
    }
    if (this.framesBuffer.length === 0) {
      this.mode = "live";
      this.displayedFrameIdx = -1;
      this.world = this.baseline ? cloneJson(this.baseline.world) : emptyWorld();
      this.emit("displaySnapshot", this.world);
      this.emitTransport();
      return;
    }
    // Fast-forward display to current latest live state.
    this.world = cloneJson(this.liveWorld);
    this.displayedFrameIdx = this.framesBuffer.length - 1;
    this.mode = "live";
    this.emit("displaySnapshot", this.world);
    this.emitTransport();
  }

  stepForward(): boolean {
    if (this.displayedFrameIdx + 1 >= this.framesBuffer.length) return false;
    if (this.mode === "live") this.mode = "paused";
    this.displayedFrameIdx += 1;
    const frame = this.framesBuffer[this.displayedFrameIdx]!;
    applyFrameToWorld(this.world, frame);
    this.emit("displayFrame", frame);
    this.emitTransport();
    return true;
  }

  stepBackward(): boolean {
    if (this.displayedFrameIdx <= -1) return false;
    if (this.mode === "live") this.mode = "paused";
    this.stopAutoPlay();
    this.displayedFrameIdx -= 1;
    this.rebuildDisplayWorld();
    this.emit("displaySnapshot", this.world);
    this.emitTransport();
    return true;
  }

  seekTo(idx: number): void {
    const target = clamp(idx, -1, this.framesBuffer.length - 1);
    if (target === this.displayedFrameIdx && this.mode === "paused") return;
    this.stopAutoPlay();
    this.mode = "paused";
    this.displayedFrameIdx = target;
    this.rebuildDisplayWorld();
    this.emit("displaySnapshot", this.world);
    this.emitTransport();
  }

  jumpToStart(): void {
    this.seekTo(-1);
  }

  jumpToLatest(): void {
    this.enterLive();
  }

  startAutoPlay(): void {
    if (this.playing) return;
    if (!this.canStepForward()) return;
    this.mode = "paused";
    this.playing = true;
    const tick = (): void => {
      const advanced = this.stepForward();
      if (!advanced) {
        // Reached end of buffer — stop. User can press ⏭ to return to live.
        this.stopAutoPlay();
        return;
      }
      const frame = this.framesBuffer[this.displayedFrameIdx];
      this.playTimer = window.setTimeout(tick, this.playbackDelayMs(frame));
    };
    this.playTimer = window.setTimeout(tick, this.tickIntervalMs);
    this.emitTransport();
  }

  stopAutoPlay(): void {
    if (this.playTimer !== null) {
      clearTimeout(this.playTimer);
      this.playTimer = null;
    }
    if (this.playing) {
      this.playing = false;
      this.emitTransport();
    }
  }

  toggleAutoPlay(): void {
    if (this.playing) this.stopAutoPlay();
    else this.startAutoPlay();
  }

  canStepForward(): boolean {
    return this.displayedFrameIdx + 1 < this.framesBuffer.length;
  }

  canStepBackward(): boolean {
    return this.displayedFrameIdx > -1;
  }

  getTransportState(): TransportState {
    return {
      mode: this.mode,
      playing: this.playing,
      displayedFrameIdx: this.displayedFrameIdx,
      bufferLength: this.framesBuffer.length,
      baselineFrameId: this.baseline?.frameId ?? 0,
      displayedFrameId:
        this.displayedFrameIdx === -1
          ? this.baseline?.frameId ?? 0
          : this.framesBuffer[this.displayedFrameIdx]?.frameId ??
            this.baseline?.frameId ??
            0,
      latestFrameId: this.latestFrameId,
    };
  }

  // ── Other state ──────────────────────────────────────────────────────────

  setTickIntervalMs(ms: number): void {
    if (this.tickIntervalMs === ms) return;
    this.tickIntervalMs = ms;
    this.emit("tickInterval", ms);
  }

  setRuntimeStatus(s: RuntimeStatus): void {
    if (this.runtimeStatus === s) return;
    this.runtimeStatus = s;
    this.emit("runtimeStatus", s);
  }

  setConnectionStatus(s: ConnectionStatus): void {
    if (this.connectionStatus === s) return;
    this.connectionStatus = s;
    this.emit("connectionStatus", s);
  }

  selectAgent(id: string | null): void {
    const next = this.selectedAgentId === id ? null : id;
    if (this.selectedAgentId === next) return;
    this.selectedAgentId = next;
    this.emit("agentSelected", next);
  }

  // ── Internals ────────────────────────────────────────────────────────────

  private rebuildDisplayWorld(): void {
    this.world = this.baseline ? cloneJson(this.baseline.world) : emptyWorld();
    for (let i = 0; i <= this.displayedFrameIdx; i++) {
      const frame = this.framesBuffer[i];
      if (frame) applyFrameToWorld(this.world, frame);
    }
  }

  private emitTransport(): void {
    this.emit("transport", this.getTransportState());
  }

  private playbackDelayMs(frame: WorldFrame | undefined): number {
    if (!frame) return this.tickIntervalMs;

    const messages = frame.logs.filter((l) => l.type === "agent.message");
    if (messages.length > 0) {
      const totalChars = messages.reduce((sum, l) => sum + l.message.length, 0);
      const readingMs = Math.max(totalChars * 120, 1500);
      return Math.min(readingMs, 8000);
    }

    const movementMs = frame.agents.reduce((max, agent) => {
      return Math.max(max, agent.movement?.durationMs ?? 0);
    }, 0);
    return Math.max(this.tickIntervalMs, movementMs + 80);
  }
}

function clamp(v: number, lo: number, hi: number): number {
  if (hi < lo) return lo;
  return v < lo ? lo : v > hi ? hi : v;
}

function trimLogs(world: WorldState): WorldState {
  if (world.logs.length > LOG_CAP) {
    world.logs = world.logs.slice(-LOG_CAP);
  }
  return world;
}

// Pure: applies a frame's deltas into a target WorldState, mutating it.
export function applyFrameToWorld(world: WorldState, frame: WorldFrame): void {
  for (const p of frame.agents) {
    const existing = world.agents[p.id];
    if (existing) {
      world.agents[p.id] = mergeAgent(existing, p);
    } else if (isAgentSeed(p)) {
      world.agents[p.id] = p as Agent;
    }
  }
  for (const p of frame.rooms) {
    const existing = world.rooms[p.id];
    if (existing) {
      world.rooms[p.id] = mergeRoom(existing, p);
    } else if (isRoomSeed(p)) {
      world.rooms[p.id] = p as Room;
    }
  }
  for (const p of frame.tasks) {
    const existing = world.tasks[p.id];
    if (existing) {
      world.tasks[p.id] = { ...existing, ...p } as Task;
    } else if (isTaskSeed(p)) {
      world.tasks[p.id] = p as Task;
    }
  }
  if (frame.logs.length > 0) {
    world.logs.push(...frame.logs);
    if (world.logs.length > LOG_CAP) {
      world.logs = world.logs.slice(-LOG_CAP);
    }
  }
}

function mergeAgent(existing: Agent, patch: AgentPatch): Agent {
  const next: Agent = { ...existing };
  for (const [k, v] of Object.entries(patch)) {
    if (k === "id") continue;
    if (k === "movement") continue;
    (next as unknown as Record<string, unknown>)[k] = v as unknown;
  }
  return next;
}

function mergeRoom(existing: Room, patch: RoomPatch): Room {
  const next: Room = { ...existing };
  for (const [k, v] of Object.entries(patch)) {
    if (k === "id") continue;
    (next as unknown as Record<string, unknown>)[k] = v as unknown;
  }
  return next;
}

function isAgentSeed(p: AgentPatch): boolean {
  return (
    typeof p.name === "string" &&
    typeof p.position === "object" &&
    p.position !== null
  );
}

function isRoomSeed(p: RoomPatch): boolean {
  return (
    typeof p.name === "string" &&
    typeof p.bounds === "object" &&
    p.bounds !== null
  );
}

function isTaskSeed(p: TaskPatch): boolean {
  return typeof p.title === "string";
}
