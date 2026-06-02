export const TILE_SIZE = 32;
export const MAP_W_TILES = 16;
export const MAP_H_TILES = 10;
export const WORLD_PIXEL_W = MAP_W_TILES * TILE_SIZE;
export const WORLD_PIXEL_H = MAP_H_TILES * TILE_SIZE;

export const DEFAULT_TICK_INTERVAL_MS = 400;

export const LOG_CAP = 500;
export const VISIBLE_LOG_CAP = 200;

export const WS_HEARTBEAT_MS = 25_000;
export const WS_RECONNECT_BASE_MS = 500;
export const WS_RECONNECT_MAX_MS = 10_000;

export const SPEED_PRESETS: number[] = [200, 400, 800, 1600];
