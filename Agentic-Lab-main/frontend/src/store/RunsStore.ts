import type { Run, ScenarioEntry, AgentDisplayProfile } from "../domain/runs";
import { isLive } from "../domain/runs";
import { HttpError, type RunsApi } from "../net/runs";
import { EventEmitter } from "./EventEmitter";

export type SelectedMode = "active" | "preview";

export interface SelectionState {
  runId: string | null;
  mode: SelectedMode | null;
}

interface RunsStoreEvents extends Record<string, unknown> {
  runsList: Run[];
  selection: SelectionState;
  loading: boolean;
  error: string;
}

const POLL_INTERVAL_MS = 3000;

export class RunsStore extends EventEmitter<RunsStoreEvents> {
  runs: Run[] = [];
  scenarios: ScenarioEntry[] = [];
  selectedRunId: string | null = null;
  selectedMode: SelectedMode | null = null;
  loading = false;

  private pollTimer: number | null = null;
  private registriesLoaded = false;

  constructor(private api: RunsApi) {
    super();
  }

  async loadAll(): Promise<void> {
    this.setLoading(true);
    try {
      const res = await this.api.list();
      this.runs = res.runs;
      this.emit("runsList", this.runs);
      if (
        this.selectedRunId !== null &&
        !this.runs.some((r) => r.runId === this.selectedRunId)
      ) {
        this.clearSelection();
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      this.emit("error", `加载失败：${msg}`);
    } finally {
      this.setLoading(false);
    }
  }

  startPolling(): void {
    this.stopPolling();
    void this.loadRegistries();
    void this.loadAll();
    this.pollTimer = window.setInterval(() => void this.loadAll(), POLL_INTERVAL_MS);
  }

  stopPolling(): void {
    if (this.pollTimer !== null) {
      clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
  }

  select(runId: string, mode?: SelectedMode): void {
    const run = this.runs.find((r) => r.runId === runId);
    const resolvedMode: SelectedMode =
      mode ?? (run && isLive(run.status) ? "active" : "preview");
    if (this.selectedRunId === runId && this.selectedMode === resolvedMode) {
      return;
    }
    this.selectedRunId = runId;
    this.selectedMode = resolvedMode;
    this.emit("selection", { runId, mode: resolvedMode });
  }

  clearSelection(): void {
    if (this.selectedRunId === null) return;
    this.selectedRunId = null;
    this.selectedMode = null;
    this.emit("selection", { runId: null, mode: null });
  }

  getSelectedRun(): Run | null {
    if (this.selectedRunId === null) return null;
    return this.runs.find((r) => r.runId === this.selectedRunId) ?? null;
  }

  getScenario(scenarioId: string | undefined): ScenarioEntry | null {
    if (!scenarioId) return null;
    return this.scenarios.find((s) => s.id === scenarioId) ?? null;
  }

  async createRun(input: {
    scenarioId: string;
    label?: string | null;
    initialTask?: string | null;
  }): Promise<Run> {
    const run = await this.api.create(input);
    await this.loadAll();
    this.select(run.runId, "active");
    return run;
  }

  async stopRun(runId: string): Promise<void> {
    try {
      await this.api.stop(runId);
    } catch (err) {
      this.emitErrorFrom(err);
    }
    await this.loadAll();
  }

  async deleteRun(runId: string): Promise<void> {
    try {
      await this.api.delete(runId);
    } catch (err) {
      this.emitErrorFrom(err);
      return;
    }
    if (this.selectedRunId === runId) {
      this.clearSelection();
    }
    await this.loadAll();
  }

  async pauseSelected(): Promise<void> {
    if (this.selectedRunId === null) return;
    try {
      await this.api.pause(this.selectedRunId);
      await this.loadAll();
    } catch (err) {
      this.emitErrorFrom(err);
    }
  }

  async playSelected(): Promise<void> {
    if (this.selectedRunId === null) return;
    try {
      await this.api.play(this.selectedRunId);
      await this.loadAll();
    } catch (err) {
      this.emitErrorFrom(err);
    }
  }

  async setSpeedSelected(ms: number): Promise<number | null> {
    if (this.selectedRunId === null) return null;
    try {
      const res = await this.api.setSpeed(this.selectedRunId, ms);
      return res.tick_interval_ms;
    } catch (err) {
      this.emitErrorFrom(err);
      return null;
    }
  }

  async seedTaskSelected(content: string): Promise<boolean> {
    if (this.selectedRunId === null) return false;
    try {
      await this.api.seedTask(this.selectedRunId, content);
      return true;
    } catch (err) {
      this.emitErrorFrom(err);
      return false;
    }
  }

  async loadRegistries(): Promise<void> {
    if (this.registriesLoaded) return;
    try {
      const res = await this.api.registries();
      this.scenarios = res.scenarios;
      this.registriesLoaded = true;
    } catch {
      // Non-fatal — UI falls back to generic profiles.
    }
  }

  getAgentDisplayProfile(
    scenarioId: string,
    agentId: string,
  ): AgentDisplayProfile | null {
    const scenario = this.getScenario(scenarioId);
    return scenario?.agentProfiles?.[agentId] ?? null;
  }

  private setLoading(b: boolean): void {
    if (this.loading === b) return;
    this.loading = b;
    this.emit("loading", b);
  }

  private emitErrorFrom(err: unknown): void {
    if (err instanceof HttpError) {
      this.emit("error", err.message);
    } else if (err instanceof Error) {
      this.emit("error", err.message);
    } else {
      this.emit("error", String(err));
    }
  }
}
