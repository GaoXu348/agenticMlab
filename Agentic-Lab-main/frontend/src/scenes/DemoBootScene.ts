import Phaser from "phaser";

export const MAP_KEY = "scitown-map";

export const SPRITE_KEYS = ["Alex", "Lucy", "Molly", "Pier", "Rob"] as const;
export type SpriteKey = (typeof SPRITE_KEYS)[number];

const FRAME_W = 16;
const FRAME_H = 32;
export const FRAMES_PER_DIR = 6;
export const DIRECTIONS = ["right", "up", "left", "down"] as const;
export type SpriteDir = (typeof DIRECTIONS)[number];

export class DemoBootScene extends Phaser.Scene {
  constructor() {
    super({ key: "DemoBootScene" });
  }

  preload(): void {
    const bar = this.add.graphics();
    const W = 200, H = 8;
    const cx = this.cameras.main.centerX;
    const cy = this.cameras.main.centerY;

    this.load.on("progress", (v: number) => {
      bar.clear();
      bar.fillStyle(0x333842);
      bar.fillRect(cx - W / 2, cy - H / 2, W, H);
      bar.fillStyle(0x4ea7ff);
      bar.fillRect(cx - W / 2, cy - H / 2, W * v, H);
    });

    this.load.tilemapTiledJSON(MAP_KEY, "/maps/scitown.phaser.json");

    for (const key of SPRITE_KEYS) {
      this.load.spritesheet(key, `/agent/${key}_run.png`, {
        frameWidth: FRAME_W,
        frameHeight: FRAME_H,
      });
    }
  }

  create(): void {
    // pre-scan tileset names so we know what images to load
    const mapData = this.cache.tilemap.get(MAP_KEY);
    if (!mapData) {
      console.error("Map data not found");
      return;
    }

    const tilesets: Array<{ name: string; image: string }> = mapData.data.tilesets;
    let loaded = 0;
    const total = tilesets.length;

    for (const ts of tilesets) {
      const imgPath = `/maps/${ts.image}`;
      if (!this.textures.exists(ts.name)) {
        this.load.image(ts.name, imgPath);
        loaded++;
      }
    }

    for (const key of SPRITE_KEYS) {
      for (let d = 0; d < DIRECTIONS.length; d++) {
        const dir = DIRECTIONS[d]!;
        const base = d * FRAMES_PER_DIR;
        this.anims.create({
          key: `${key}-walk-${dir}`,
          frames: this.anims.generateFrameNumbers(key, {
            start: base,
            end: base + FRAMES_PER_DIR - 2,
          }),
          frameRate: 8,
          repeat: -1,
        });
        this.anims.create({
          key: `${key}-idle-${dir}`,
          frames: [{ key, frame: base + FRAMES_PER_DIR - 1 }],
          frameRate: 1,
        });
      }
    }

    if (loaded > 0) {
      this.load.once("complete", () => {
        this.scene.start("DemoScene");
      });
      this.load.start();
    } else {
      this.scene.start("DemoScene");
    }
  }
}
