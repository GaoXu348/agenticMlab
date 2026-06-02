import {
  WS_HEARTBEAT_MS,
  WS_RECONNECT_BASE_MS,
  WS_RECONNECT_MAX_MS,
} from "../config/world";
import type { WsMessage } from "../domain/frames";
import type { ConnectionStatus } from "../store/WorldStore";

export type WsStatusListener = (s: ConnectionStatus) => void;
export type WsMessageHandler = (msg: WsMessage) => void;
export type WsUnknownRunHandler = () => void;

interface WsClientOptions {
  url: string;
  runId: string;
  onStatus?: WsStatusListener;
  onUnknownRun?: WsUnknownRunHandler;
}

export class WsClient {
  private url: string;
  private runId: string;
  private socket: WebSocket | null = null;
  private reconnectAttempt = 0;
  private heartbeatTimer: number | null = null;
  private reconnectTimer: number | null = null;
  private closedByUser = false;
  private handlers = new Set<WsMessageHandler>();
  private onStatus: WsStatusListener | undefined;
  private onUnknownRun: WsUnknownRunHandler | undefined;

  constructor(opts: WsClientOptions) {
    if (!opts.runId) {
      throw new Error("[ws] runId is required");
    }
    this.url = opts.url;
    this.runId = opts.runId;
    this.onStatus = opts.onStatus;
    this.onUnknownRun = opts.onUnknownRun;
  }

  connect(): void {
    this.closedByUser = false;
    this.openSocket();
  }

  close(): void {
    this.closedByUser = true;
    this.stopHeartbeat();
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.socket) {
      try {
        this.socket.close(1000, "client closed");
      } catch {
        // ignore
      }
      this.socket = null;
    }
    this.setStatus("closed");
  }

  onMessage(handler: WsMessageHandler): () => void {
    this.handlers.add(handler);
    return () => this.handlers.delete(handler);
  }

  private openSocket(): void {
    const fullUrl = `${this.url}?runId=${encodeURIComponent(this.runId)}&mode=live`;
    this.setStatus(this.reconnectAttempt === 0 ? "connecting" : "reconnecting");
    let socket: WebSocket;
    try {
      socket = new WebSocket(fullUrl);
    } catch (err) {
      console.error("[ws] construct failed:", err);
      this.scheduleReconnect();
      return;
    }
    this.socket = socket;

    socket.onopen = () => {
      this.reconnectAttempt = 0;
      this.startHeartbeat();
      this.setStatus("open");
    };

    socket.onmessage = (ev) => {
      let msg: WsMessage;
      try {
        msg = JSON.parse(typeof ev.data === "string" ? ev.data : "") as WsMessage;
      } catch (err) {
        console.warn("[ws] bad json:", err);
        return;
      }
      if (msg.type === "pong") return;
      if (msg.type === "error" && msg.reason === "unknown_run") {
        this.closedByUser = true;
        if (this.onUnknownRun) this.onUnknownRun();
        return;
      }
      for (const h of this.handlers) {
        try {
          h(msg);
        } catch (err) {
          console.error("[ws] handler threw:", err);
        }
      }
    };

    socket.onerror = (ev) => {
      console.warn("[ws] error event:", ev);
    };

    socket.onclose = () => {
      this.stopHeartbeat();
      this.socket = null;
      if (this.closedByUser) {
        this.setStatus("closed");
        return;
      }
      this.scheduleReconnect();
    };
  }

  private scheduleReconnect(): void {
    if (this.closedByUser) return;
    const base = WS_RECONNECT_BASE_MS * Math.pow(2, this.reconnectAttempt);
    const capped = Math.min(WS_RECONNECT_MAX_MS, base);
    const jitter = capped * (0.8 + Math.random() * 0.4);
    this.reconnectAttempt += 1;
    this.setStatus("reconnecting");
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer);
    }
    this.reconnectTimer = window.setTimeout(() => {
      this.reconnectTimer = null;
      this.openSocket();
    }, jitter);
  }

  private startHeartbeat(): void {
    this.stopHeartbeat();
    this.heartbeatTimer = window.setInterval(() => {
      if (this.socket && this.socket.readyState === WebSocket.OPEN) {
        try {
          this.socket.send(JSON.stringify({ type: "ping" }));
        } catch {
          // close handler will reconnect
        }
      }
    }, WS_HEARTBEAT_MS);
  }

  private stopHeartbeat(): void {
    if (this.heartbeatTimer !== null) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
  }

  private setStatus(s: ConnectionStatus): void {
    if (this.onStatus) this.onStatus(s);
  }
}
