import type { SnapshotPayload, WorldFrame } from "../domain/frames";

const DEFAULT_TIMEOUT_MS = 5000;

interface FetchOptions {
  method?: "GET" | "POST";
  body?: unknown;
  timeoutMs?: number;
  query?: Record<string, string | number | undefined>;
}

export interface HealthResponse {
  ok: boolean;
  heartbeat: boolean;
  runCount: number;
}

export interface FramesResponse {
  runId: string;
  frames: WorldFrame[];
}

export class HttpClient {
  constructor(private baseUrl: string) {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
  }

  health(): Promise<HealthResponse> {
    return this.request<HealthResponse>("/api/health");
  }

  snapshot(runId: string, mode?: "latest" | "initial"): Promise<SnapshotPayload> {
    return this.request<SnapshotPayload>("/api/snapshot", {
      query: { runId, mode: mode ?? "latest" },
    });
  }

  frames(opts: {
    runId: string;
    fromFrame: number;
    toFrame: number;
  }): Promise<FramesResponse> {
    return this.request<FramesResponse>("/api/frames", {
      query: {
        runId: opts.runId,
        from_frame: opts.fromFrame,
        to_frame: opts.toFrame,
      },
    });
  }

  private async request<T>(path: string, opts: FetchOptions = {}): Promise<T> {
    const method = opts.method ?? "GET";
    const url = this.buildUrl(path, opts.query);
    const ctrl = new AbortController();
    const timeoutMs = opts.timeoutMs ?? DEFAULT_TIMEOUT_MS;
    const timeout = setTimeout(() => ctrl.abort(), timeoutMs);
    const init: RequestInit = {
      method,
      signal: ctrl.signal,
      headers: opts.body !== undefined ? { "Content-Type": "application/json" } : {},
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    };
    try {
      const res = await fetch(url, init);
      const text = await res.text();
      if (!res.ok) {
        throw new Error(`HTTP ${res.status} ${method} ${path}: ${text || res.statusText}`);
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
