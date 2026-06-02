import Phaser from "phaser";

import { SCITOWN_MAP_KEY, SCITOWN_MAP_PATH } from "../render/TmxBackground";

export const AGENT_SPRITE_KEYS = ["Alex", "Lucy", "Molly", "Pier", "Rob", "Dan", "kid_Abby"] as const;
export type AgentSpriteKey = (typeof AGENT_SPRITE_KEYS)[number];

const FRAME_W = 16;
const FRAME_H = 32;
const FRAMES_PER_DIR = 6;
const DIRECTIONS = ["right", "up", "left", "down"] as const;

export class BootScene extends Phaser.Scene {
  constructor() {
    super({ key: "BootScene" });
  }

  preload(): void {
    this.load.tilemapTiledJSON(SCITOWN_MAP_KEY, SCITOWN_MAP_PATH);

    for (const key of AGENT_SPRITE_KEYS) {
      this.load.spritesheet(key, `/agent/${key}_run.png`, {
        frameWidth: FRAME_W,
        frameHeight: FRAME_H,
      });
    }

    this.load.once("loaderror", (file: Phaser.Loader.File) => {
      if (AGENT_SPRITE_KEYS.includes(file.key as AgentSpriteKey)) {
        console.warn(`[boot] ${file.key} sprite failed to load; using fallback shapes.`);
        this.registry.set("useAgentSpriteSheet", false);
      }
    });
  }

  create(): void {
    this.loadScitownTilesetsThenStart();
  }

  private loadScitownTilesetsThenStart(): void {
    const mapData = this.cache.tilemap.get(SCITOWN_MAP_KEY);
    const tilesets = mapData?.data?.tilesets as Array<{ name: string; image: string }> | undefined;
    let pending = 0;

    for (const ts of tilesets ?? []) {
      if (!this.textures.exists(ts.name)) {
        this.load.image(ts.name, `/maps/${ts.image}`);
        pending += 1;
      }
    }

    this.createAgentAnimations();

    if (pending > 0) {
      this.load.once("complete", () => this.scene.start("LabScene"));
      this.load.start();
    } else {
      this.scene.start("LabScene");
    }
  }

  private createAgentAnimations(): void {
    const allSpritesLoaded = AGENT_SPRITE_KEYS.every((key) => this.textures.exists(key));
    this.registry.set("useAgentSpriteSheet", allSpritesLoaded);
    if (!allSpritesLoaded) return;

    for (const key of AGENT_SPRITE_KEYS) {
      for (let d = 0; d < DIRECTIONS.length; d++) {
        const dir = DIRECTIONS[d]!;
        const base = d * FRAMES_PER_DIR;
        if (!this.anims.exists(`${key}-walk-${dir}`)) {
          this.anims.create({
            key: `${key}-walk-${dir}`,
            frames: this.anims.generateFrameNumbers(key, {
              start: base,
              end: base + FRAMES_PER_DIR - 2,
            }),
            frameRate: 8,
            repeat: -1,
          });
        }
        if (!this.anims.exists(`${key}-idle-${dir}`)) {
          this.anims.create({
            key: `${key}-idle-${dir}`,
            frames: [{ key, frame: base + FRAMES_PER_DIR - 1 }],
            frameRate: 1,
          });
        }
      }
    }
  }
}
