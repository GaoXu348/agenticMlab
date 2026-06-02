import type { AgentStatus } from "../domain/types";

export const PALETTE = {
  bg: 0x0f1419,
  grid: 0x1e2329,
  agentLabel: 0xffffff,
} as const;

interface RoomColor {
  fill: number;
  stroke: number;
}

const ROOM_COLORS: Record<string, RoomColor> = {
  home: { fill: 0x3d5a80, stroke: 0x98c1d9 },
  well: { fill: 0x2d6a4f, stroke: 0x52b788 },
  mine: { fill: 0x7b5e3b, stroke: 0xc9a96e },
  workshop: { fill: 0x6b3a6b, stroke: 0xb07ab0 },
  storage: { fill: 0x3a5a7b, stroke: 0x7ba8c9 },
  factory: { fill: 0x8b5e2b, stroke: 0xd4915e },
  reservoir: { fill: 0x1e3a5f, stroke: 0x4a90e2 },
  hub: { fill: 0x4a4e69, stroke: 0x9a8c98 },
  literature: { fill: 0x4a4e69, stroke: 0x9a8c98 },
  fabrication: { fill: 0x4a4e69, stroke: 0x9a8c98 },
  characterization: { fill: 0x4a4e69, stroke: 0x9a8c98 },
  mechanism: { fill: 0x4a4e69, stroke: 0x9a8c98 },
};

const DEFAULT_ROOM_COLOR: RoomColor = { fill: 0x4a4e69, stroke: 0x9a8c98 };

function hashColor(s: string): RoomColor {
  let h = 0;
  for (let i = 0; i < s.length; i++) {
    h = ((h << 5) - h + s.charCodeAt(i)) | 0;
  }
  const hue = Math.abs(h) % 360;
  const fillR = Math.round(40 + 30 * Math.cos((hue * Math.PI) / 180));
  const fillG = Math.round(40 + 30 * Math.cos(((hue - 120) * Math.PI) / 180));
  const fillB = Math.round(40 + 30 * Math.cos(((hue - 240) * Math.PI) / 180));
  const strokeR = Math.min(255, fillR + 80);
  const strokeG = Math.min(255, fillG + 80);
  const strokeB = Math.min(255, fillB + 80);
  return {
    fill: (fillR << 16) | (fillG << 8) | fillB,
    stroke: (strokeR << 16) | (strokeG << 8) | strokeB,
  };
}

export function colorForRoom(t: string): RoomColor {
  return ROOM_COLORS[t] ?? hashColor(t) ?? DEFAULT_ROOM_COLOR;
}

const AGENT_STATUS_TINT: Record<AgentStatus, number> = {
  idle: 0xe0e8f0,
  moving: 0xffffff,
  working: 0xffd166,
  waiting: 0x4ea7ff,
  error: 0xff6b6b,
  offline: 0x666666,
};

export function tintForAgentStatus(s: AgentStatus): number {
  return AGENT_STATUS_TINT[s] ?? 0xe0e8f0;
}

export function hexStringToInt(hex: string): number {
  return parseInt(hex.replace("#", ""), 16);
}
