import Phaser from "phaser";
import { MAP_KEY, FRAMES_PER_DIR } from "./DemoBootScene";
import type { SpriteDir, SpriteKey } from "./DemoBootScene";

interface DemoAgent {
  name: string;
  spriteKey: SpriteKey;
  sprite: Phaser.GameObjects.Sprite;
  label: Phaser.GameObjects.Text;
  target: { x: number; y: number } | null;
  speed: number;
  dir: SpriteDir;
  idleTimer: number;
}

const AGENT_DEFS: { name: string; spriteKey: SpriteKey }[] = [
  { name: "Alex", spriteKey: "Alex" },
  { name: "Lucy", spriteKey: "Lucy" },
  { name: "Molly", spriteKey: "Molly" },
  { name: "Pier", spriteKey: "Pier" },
  { name: "Rob", spriteKey: "Rob" },
  { name: "Alex Jr.", spriteKey: "Alex" },
];

const WAYPOINTS = [
  { x: 320, y: 480 },
  { x: 480, y: 320 },
  { x: 640, y: 700 },
  { x: 400, y: 900 },
  { x: 800, y: 500 },
  { x: 900, y: 800 },
  { x: 1000, y: 700 },
  { x: 750, y: 1000 },
  { x: 1100, y: 1100 },
  { x: 1400, y: 400 },
  { x: 1600, y: 600 },
  { x: 1800, y: 800 },
  { x: 1500, y: 1000 },
  { x: 2000, y: 1200 },
  { x: 600, y: 1200 },
  { x: 1200, y: 300 },
  { x: 200, y: 600 },
  { x: 1000, y: 1300 },
];

export class DemoScene extends Phaser.Scene {
  private agents: DemoAgent[] = [];
  private mapW = 0;
  private mapH = 0;
  private walkable: boolean[][] = [];
  private tileSize = 16;
  private walkableWaypoints: { x: number; y: number }[] = [];

  constructor() {
    super({ key: "DemoScene" });
  }

  create(): void {
    const map = this.make.tilemap({ key: MAP_KEY });

    const tilesetImages: Phaser.Tilemaps.Tileset[] = [];
    for (const tsData of map.tilesets) {
      const ts = map.addTilesetImage(tsData.name, tsData.name);
      if (ts) tilesetImages.push(ts);
    }

    const RENDER_LAYERS = [
      "floor", "blanket", "Wall", "building", "plant",
      "staff1", "staff", "staff0", "Window",
    ];

    for (const name of RENDER_LAYERS) {
      const layer = map.createLayer(name, tilesetImages);
      if (layer) {
        layer.setDepth(RENDER_LAYERS.indexOf(name));
      }
    }

    this.mapW = map.widthInPixels;
    this.mapH = map.heightInPixels;
    this.tileSize = map.tileWidth;

    this.buildWalkableGrid(map);

    this.cameras.main.setBounds(0, 0, this.mapW, this.mapH);
    this.cameras.main.centerOn(this.mapW / 2, this.mapH / 2);
    this.cameras.main.setZoom(
      Math.min(1280 / this.mapW, 800 / this.mapH) * 1.8,
    );

    this.spawnAgents();
    this.setupCamera();
  }

  private spawnAgents(): void {
    for (let i = 0; i < AGENT_DEFS.length; i++) {
      const def = AGENT_DEFS[i]!;
      const wp = this.walkableWaypoints[
        Math.floor(Math.random() * this.walkableWaypoints.length)
      ] ?? this.walkableWaypoints[0]!;

      const sprite = this.add.sprite(wp.x, wp.y, def.spriteKey, 0);
      sprite.setOrigin(0.5, 1);
      sprite.setScale(1.5);
      sprite.setDepth(100);

      const label = this.add
        .text(wp.x, wp.y - sprite.displayHeight - 2, def.name, {
          fontFamily: "ui-sans-serif, system-ui, sans-serif",
          fontSize: "10px",
          color: "#ffffff",
          stroke: "#000",
          strokeThickness: 3,
        })
        .setOrigin(0.5, 1)
        .setDepth(101);

      this.agents.push({
        name: def.name,
        spriteKey: def.spriteKey,
        sprite,
        label,
        target: null,
        speed: 40 + Math.random() * 30,
        dir: "down",
        idleTimer: Math.random() * 2,
      });
    }
  }

  private pickTarget(agent: DemoAgent): void {
    const wps = this.walkableWaypoints;
    const candidates = wps.filter(
      (wp) =>
        Math.abs(wp.x - agent.sprite.x) > 50 ||
        Math.abs(wp.y - agent.sprite.y) > 50,
    );
    const wp = candidates[Math.floor(Math.random() * candidates.length)] ?? wps[0]!;
    agent.target = { x: wp.x, y: wp.y };
    const dx = agent.target.x - agent.sprite.x;
    const dy = agent.target.y - agent.sprite.y;
    if (Math.abs(dx) > 2) {
      agent.dir = dx > 0 ? "right" : "left";
    } else {
      agent.dir = dy > 0 ? "down" : "up";
    }
    agent.sprite.play(`${agent.spriteKey}-walk-${agent.dir}`, true);
  }

  override update(_time: number, delta: number): void {
    const dt = delta / 1000;
    for (const agent of this.agents) {
      if (!agent.target) {
        agent.idleTimer -= dt;
        if (agent.idleTimer <= 0) {
          this.pickTarget(agent);
        }
        continue;
      }

      const dx = agent.target.x - agent.sprite.x;
      const dy = agent.target.y - agent.sprite.y;
      const step = agent.speed * dt;

      let mx = 0;
      let my = 0;
      if (Math.abs(dx) > 2) {
        mx = Math.sign(dx) * Math.min(step, Math.abs(dx));
        agent.dir = dx > 0 ? "right" : "left";
      } else if (Math.abs(dy) > 2) {
        my = Math.sign(dy) * Math.min(step, Math.abs(dy));
        agent.dir = dy > 0 ? "down" : "up";
      }

      if (mx === 0 && my === 0) {
        agent.sprite.x = agent.target.x;
        agent.sprite.y = agent.target.y;
        agent.target = null;
        agent.idleTimer = 1 + Math.random() * 3;
        agent.sprite.play(`${agent.spriteKey}-idle-${agent.dir}`, true);
      } else {
        const nx = agent.sprite.x + mx;
        const ny = agent.sprite.y + my;
        if (this.isWalkablePixel(nx, ny)) {
          agent.sprite.x = nx;
          agent.sprite.y = ny;
        } else {
          agent.target = null;
          agent.idleTimer = 0.5;
          agent.sprite.play(`${agent.spriteKey}-idle-${agent.dir}`, true);
        }
        const walkKey = `${agent.spriteKey}-walk-${agent.dir}`;
        if (agent.sprite.anims.currentAnim?.key !== walkKey) {
          agent.sprite.play(walkKey, true);
        }
      }

      agent.label.setPosition(
        agent.sprite.x,
        agent.sprite.y - agent.sprite.displayHeight - 2,
      );
      agent.sprite.setDepth(100 + agent.sprite.y / this.mapH);
      agent.label.setDepth(agent.sprite.depth + 0.01);
    }
  }

  private buildWalkableGrid(map: Phaser.Tilemaps.Tilemap): void {
    const cols = map.width;
    const rows = map.height;
    this.walkable = Array.from({ length: rows }, () => Array(cols).fill(false) as boolean[]);

    const layer = map.getLayer("walkableMask");
    if (!layer) {
      console.warn("walkableMask layer not found, all tiles walkable");
      this.walkable = Array.from({ length: rows }, () => Array(cols).fill(true) as boolean[]);
    } else {
      for (let y = 0; y < rows; y++) {
        for (let x = 0; x < cols; x++) {
          const tile = layer.data[y]?.[x];
          if (tile && tile.index > 0) {
            this.walkable[y]![x] = true;
          }
        }
      }
    }

    // sample walkable tiles as waypoints (every 8 tiles to keep count reasonable)
    this.walkableWaypoints = [];
    const step = 8;
    for (let y = 0; y < rows; y += step) {
      for (let x = 0; x < cols; x += step) {
        if (this.walkable[y]?.[x]) {
          this.walkableWaypoints.push({
            x: x * this.tileSize + this.tileSize / 2,
            y: y * this.tileSize + this.tileSize / 2,
          });
        }
      }
    }

    if (this.walkableWaypoints.length === 0) {
      this.walkableWaypoints = WAYPOINTS;
    }
    console.log(`Walkable waypoints: ${this.walkableWaypoints.length}`);
  }

  private isWalkablePixel(px: number, py: number): boolean {
    const tx = Math.floor(px / this.tileSize);
    const ty = Math.floor(py / this.tileSize);
    return this.walkable[ty]?.[tx] ?? false;
  }

  private setupCamera(): void {
    const cam = this.cameras.main;

    this.input.on(
      "wheel",
      (_p: Phaser.Input.Pointer, _go: unknown[], _dx: number, dy: number) => {
        const z = Phaser.Math.Clamp(cam.zoom + (dy > 0 ? -0.08 : 0.08), 0.3, 4);
        cam.setZoom(z);
      },
    );

    let dragging = false;
    let dragX = 0;
    let dragY = 0;

    this.input.on("pointerdown", (p: Phaser.Input.Pointer) => {
      if (p.rightButtonDown() || p.middleButtonDown()) {
        dragging = true;
        dragX = p.x;
        dragY = p.y;
      }
    });
    this.input.on("pointermove", (p: Phaser.Input.Pointer) => {
      if (dragging) {
        cam.scrollX -= (p.x - dragX) / cam.zoom;
        cam.scrollY -= (p.y - dragY) / cam.zoom;
        dragX = p.x;
        dragY = p.y;
      }
    });
    this.input.on("pointerup", () => {
      dragging = false;
    });

    this.input.keyboard?.on("keydown-ZERO", () => {
      cam.setZoom(Math.min(1280 / this.mapW, 800 / this.mapH) * 1.8);
      cam.centerOn(this.mapW / 2, this.mapH / 2);
    });
  }
}
