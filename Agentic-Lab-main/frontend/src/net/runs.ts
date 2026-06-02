import type { Run, ScenarioEntry } from "../domain/runs";

const DEFAULT_TIMEOUT_MS = 5000;

interface RequestInit {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  timeoutMs?: number;
  query?: Record<string, string | number | undefined>;
}

export class HttpError extends Error {
  constructor(
    public readonly status: number,
    public readonly body: string,
    message: string,
  ) {
    super(message);
  }
}

export class RunsApi {
  constructor(private baseUrl: string) {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
  }

  registries(): Promise<{ scenarios: ScenarioEntry[] }> {
    return this.request("/api/registries");
  }

  list(): Promise<{ runs: Run[] }> {
    return this.request("/api/runs");
  }

  get(runId: string): Promise<Run> {
    return this.request(`/api/runs/${encodeURIComponent(runId)}`);
  }

  create(input: {
    scenarioId: string;
    label?: string | null;
    initialTask?: string | null;
  }): Promise<Run> {
    return this.request("/api/runs", { method: "POST", body: input });
  }

  patch(runId: string, input: { label?: string | null }): Promise<Run> {
    return this.request(`/api/runs/${encodeURIComponent(runId)}`, {
      method: "PATCH",
      body: input,
    });
  }

  stop(runId: string): Promise<{ ok: boolean; status: string; run: Run }> {
    return this.request(`/api/runs/${encodeURIComponent(runId)}/stop`, {
      method: "POST",
    });
  }

  delete(runId: string): Promise<{ ok: boolean }> {
    return this.request(`/api/runs/${encodeURIComponent(runId)}`, {
      method: "DELETE",
    });
  }

  pause(runId: string): Promise<{ ok: boolean; status: string; run: Run }> {
    return this.request(`/api/runs/${encodeURIComponent(runId)}/control/pause`, {
      method: "POST",
    });
  }

  play(runId: string): Promise<{ ok: boolean; status: string; run: Run }> {
    return this.request(`/api/runs/${encodeURIComponent(runId)}/control/play`, {
      method: "POST",
    });
  }

  setSpeed(
    runId: string,
    tickIntervalMs: number,
  ): Promise<{ ok: boolean; tick_interval_ms: number; run: Run }> {
    return this.request(`/api/runs/${encodeURIComponent(runId)}/control/speed`, {
      method: "POST",
      body: { tick_interval_ms: tickIntervalMs },
    });
  }

  seedTask(runId: string, content: string): Promise<{ ok: boolean; seeded: string }> {
    return this.request(`/api/runs/${encodeURIComponent(runId)}/tasks`, {
      method: "POST",
      body: { content },
    });
  }

  private async request<T>(path: string, opts: RequestInit = {}): Promise<T> {
    const method = opts.method ?? "GET";
    const url = this.buildUrl(path, opts.query);
    const ctrl = new AbortController();
    const timeoutMs = opts.timeoutMs ?? DEFAULT_TIMEOUT_MS;
    const timeout = setTimeout(() => ctrl.abort(), timeoutMs);
    const init: globalThis.RequestInit = {
      method,
      signal: ctrl.signal,
      headers: opts.body !== undefined ? { "Content-Type": "application/json" } : {},
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    };
    try {
      const res = await fetch(url, init);
      const text = await res.text();
      if (!res.ok) {
        let message = `HTTP ${res.status} ${method} ${path}`;
        try {
          const parsed = JSON.parse(text);
          if (parsed && typeof parsed.error === "string") {
            message = parsed.error;
          }
        } catch {
          if (text) message = text;
        }
        throw new HttpError(res.status, text, message);
      }
      return text ? (JSON.parse(text) as T) : ({} as T);
    } finally {
      clearTimeout(timeout);
    }
  }

  private buildUrl(path: string, query?: Record<string, string | number | undefined>): string {
    const url = new URL(this.baseUrl + path);
    if (query) {
      for (const [k, v] of Object.entries(query)) {
        if (v === undefined || v === null) continue;
        url.searchParams.set(k, String(v));
      }
    }
    return url.toString();
  }
}
