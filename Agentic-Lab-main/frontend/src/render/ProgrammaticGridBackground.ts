import Phaser from "phaser";

import {
  MAP_H_TILES,
  MAP_W_TILES,
  TILE_SIZE,
  WORLD_PIXEL_H,
  WORLD_PIXEL_W,
} from "../config/world";
import type { WorldState } from "../domain/types";
import { colorForRoom, PALETTE } from "./colors";
import type { MapBackgroundRenderer } from "./MapBackgroundRenderer";

export class ProgrammaticGridBackground implements MapBackgroundRenderer {
  getWorldWidth(): number {
    return WORLD_PIXEL_W;
  }

  getWorldHeight(): number {
    return WORLD_PIXEL_H;
  }

  render(scene: Phaser.Scene, world: WorldState): Phaser.GameObjects.GameObject[] {
    const out: Phaser.GameObjects.GameObject[] = [];

    // 背景渐变
    const bg = scene.add.rectangle(0, 0, WORLD_PIXEL_W, WORLD_PIXEL_H, PALETTE.bg);
    bg.setOrigin(0, 0);
    out.push(bg);

    // 更细腻的网格
    const grid = scene.add.graphics();
    grid.lineStyle(1, PALETTE.grid, 0.3);
    for (let x = 0; x <= MAP_W_TILES; x++) {
      const px = x * TILE_SIZE;
      grid.beginPath();
      grid.moveTo(px, 0);
      grid.lineTo(px, WORLD_PIXEL_H);
      grid.strokePath();
    }
    for (let y = 0; y <= MAP_H_TILES; y++) {
      const py = y * TILE_SIZE;
      grid.beginPath();
      grid.moveTo(0, py);
      grid.lineTo(WORLD_PIXEL_W, py);
      grid.strokePath();
    }
    out.push(grid);

    // 房间渲染 - 添加圆角和阴影效果
    for (const room of Object.values(world.rooms)) {
      const c = colorForRoom(room.type);

      // 阴影层
      const shadow = scene.add.graphics();
      shadow.fillStyle(0x000000, 0.2);
      shadow.fillRoundedRect(
        room.bounds.x + 2,
        room.bounds.y + 2,
        room.bounds.width,
        room.bounds.height,
        8
      );
      out.push(shadow);

      // 主体 - 使用圆角矩形
      const rect = scene.add.graphics();
      rect.fillStyle(c.fill, 0.4);
      rect.fillRoundedRect(
        room.bounds.x,
        room.bounds.y,
        room.bounds.width,
        room.bounds.height,
        8
      );
      rect.lineStyle(2, c.stroke, 0.9);
      rect.strokeRoundedRect(
        room.bounds.x,
        room.bounds.y,
        room.bounds.width,
        room.bounds.height,
        8
      );
      out.push(rect);

      // 内部高光效果
      const highlight = scene.add.graphics();
      highlight.lineStyle(1, 0xffffff, 0.15);
      highlight.strokeRoundedRect(
        room.bounds.x + 2,
        room.bounds.y + 2,
        room.bounds.width - 4,
        room.bounds.height - 4,
        6
      );
      out.push(highlight);
    }

    return out;
  }
}
