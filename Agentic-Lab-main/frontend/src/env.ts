const ENV = import.meta.env as Record<string, string | undefined>;

function fallbackHttp(): string {
  if (typeof window !== "undefined") {
    return `${window.location.protocol}//${window.location.hostname}:8000`;
  }
  return "http://localhost:8000";
}

function fallbackWs(): string {
  if (typeof window !== "undefined") {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${proto}//${window.location.hostname}:8000/ws/observe`;
  }
  return "ws://localhost:8000/ws/observe";
}

const _httpRaw = ENV.VITE_BACKEND_HTTP;
const _wsRaw = ENV.VITE_BACKEND_WS;

if (!_httpRaw) {
  console.warn("[env] VITE_BACKEND_HTTP not set; using fallback");
}
if (!_wsRaw) {
  console.warn("[env] VITE_BACKEND_WS not set; using fallback");
}

export const BACKEND_HTTP: string = (_httpRaw ?? fallbackHttp()).replace(/\/+$/, "");
export const BACKEND_WS: string = _wsRaw ?? fallbackWs();
