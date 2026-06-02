import Phaser from "phaser";

import { DEFAULT_TICK_INTERVAL_MS } from "../config/world";
import type { WorldFrame } from "../domain/frames";
import type { ScenarioEntry } from "../domain/runs";
import type { Agent, PixelCoord, Room, WorldState } from "../domain/types";
import { AgentSprite } from "../render/AgentSprite";
import type { MapBackgroundRenderer } from "../render/MapBackgroundRenderer";
import { ProgrammaticGridBackground } from "../render/ProgrammaticGridBackground";
import { TmxBackground } from "../render/TmxBackground";
import { spriteKeyForAgent } from "../shared/sprites";
import type { RunsStore } from "../store/RunsStore";
import type { WorldStore } from "../store/WorldStore";
import type { AgentSpriteKey } from "./BootScene";

export interface LabSceneInit {
  store: WorldStore;
  runsStore: RunsStore;
  bg?: MapBackgroundRenderer;
}

export class LabScene extends Phaser.Scene {
  private static readonly MIN_ZOOM = 0.25;
  private static readonly MAX_ZOOM = 3;

  private store!: WorldStore;
  private runsStore!: RunsStore;
  private bg!: MapBackgroundRenderer;
  private bgLayer!: Phaser.GameObjects.Container;
  private labelLayer!: Phaser.GameObjects.Container;
  private agentLayer!: Phaser.GameObjects.Container;
  private roomLabels = new Map<string, Phaser.GameObjects.Text>();
  private agents = new Map<string, AgentSprite>();
  private unsubs: Array<() => void> = [];
  private currentTickMs = DEFAULT_TICK_INTERVAL_MS;
  private useSpriteSheet = false;

  constructor() {
    super({ key: "LabScene" });
  }

  init(data: Partial<LabSceneInit> = {}): void {
    const store = data.store ?? (this.registry.get("__store") as WorldStore | undefined);
    if (!store) {
      throw new Error("[LabScene] WorldStore not provided via init() or registry");
    }
    this.store = store;
    this.runsStore = data.runsStore ?? (this.registry.get("__runsStore") as RunsStore);
    const bg =
      data.bg ?? (this.registry.get("__bg") as MapBackgroundRenderer | undefined);
    this.bg = data.bg ?? rendererForMapKind(this.store.mapKind) ?? bg ?? new ProgrammaticGridBackground();
  }

  create(): void {
    this.useSpriteSheet = this.registry.get("useAgentSpriteSheet") === true;

    this.bgLayer = this.add.container(0, 0).setDepth(0);
    this.labelLayer = this.add.container(0, 0).setDepth(99);
    this.agentLayer = this.add.container(0, 0).setDepth(100);

    this.resetCamera();
    this.scale.on(Phaser.Scale.Events.RESIZE, this.resetCamera, this);

    this.setupZoomControls();

    this.currentTickMs = this.store.tickIntervalMs;

    this.unsubs.push(
      this.store.on("displaySnapshot", (world) => this.rebuildAll(world)),
      this.store.on("displayFrame", (frame) => this.applyFramePatches(frame)),
      this.store.on("tickInterval", (ms) => {
        this.currentTickMs = ms;
      }),
      this.store.on("mapKind", (kind) => {
        this.bg = rendererForMapKind(kind);
        this.rebuildAll(this.store.world);
        this.resetCamera();
      }),
    );

    this.unsubs.push(
      this.store.on("displayFrame", (frame) => {
        for (const log of frame.logs) {
          if (log.type === "agent.message" && log.sourceId) {
            const sprite = this.agents.get(log.sourceId);
            if (sprite) {
              const match = log.message.match(/→\s*[^:]+:\s*(.+)$/);
              const content = match?.[1] ?? log.message;
              sprite.showMessage(content);
              this.faceAgentsInConversation(log.sourceId);
            }
          }
        }
      })
    );

    this.input.on("gameobjectdown", (
      _pointer: Phaser.Input.Pointer,
      gameObject: Phaser.GameObjects.GameObject,
    ) => {
      const agentId = gameObject.getData("agentId") as string | undefined;
      if (agentId && this.agents.has(agentId)) {
        this.store.selectAgent(agentId);
      }
    });

    this.input.on("pointerdown", (pointer: Phaser.Input.Pointer) => {
      if (!pointer.leftButtonDown() || pointer.rightButtonDown() || pointer.middleButtonDown()) return;
      const hitObjects = this.input.hitTestPointer(pointer);
      const hitAgent = hitObjects.some((obj: Phaser.GameObjects.GameObject) =>
        obj.getData("agentId") != null,
      );
      if (!hitAgent && this.store.selectedAgentId !== null) {
        this.store.selectAgent(this.store.selectedAgentId);
      }
    });

    this.unsubs.push(
      this.store.on("agentSelected", (agentId) => {
        for (const [id, sprite] of this.agents) {
          sprite.setSelected(id === agentId);
        }
      }),
    );

    if (this.store.hasSnapshot) {
      this.rebuildAll(this.store.world);
    }

    this.events.once(Phaser.Scenes.Events.SHUTDOWN, () => this.cleanup());
    this.events.once(Phaser.Scenes.Events.DESTROY, () => this.cleanup());
  }

  private setupZoomControls(): void {
    const camera = this.cameras.main;

    this.input.on("wheel", (pointer: Phaser.Input.Pointer, gameObjects: any[], deltaX: number, deltaY: number) => {
      const zoomDelta = deltaY > 0 ? -0.1 : 0.1;
      const newZoom = Phaser.Math.Clamp(camera.zoom + zoomDelta, LabScene.MIN_ZOOM, LabScene.MAX_ZOOM);
      camera.setZoom(newZoom);
    });

    let isDragging = false;
    let dragStartX = 0;
    let dragStartY = 0;

    this.input.on("pointerdown", (pointer: Phaser.Input.Pointer) => {
      if (pointer.rightButtonDown() || pointer.middleButtonDown()) {
        isDragging = true;
        dragStartX = pointer.x;
        dragStartY = pointer.y;
      }
    });

    this.input.on("pointermove", (pointer: Phaser.Input.Pointer) => {
      if (isDragging) {
        const deltaX = pointer.x - dragStartX;
        const deltaY = pointer.y - dragStartY;
        camera.scrollX -= deltaX / camera.zoom;
        camera.scrollY -= deltaY / camera.zoom;
        dragStartX = pointer.x;
        dragStartY = pointer.y;
      }
    });

    this.input.on("pointerup", (pointer: Phaser.Input.Pointer) => {
      if (!pointer.rightButtonDown() && !pointer.middleButtonDown()) {
        isDragging = false;
      }
    });

    this.input.keyboard?.on("keydown-ZERO", () => {
      this.resetCamera();
    });

    this.input.keyboard?.on("keydown-PLUS", () => {
      camera.setZoom(Phaser.Math.Clamp(camera.zoom + 0.2, LabScene.MIN_ZOOM, LabScene.MAX_ZOOM));
    });

    this.input.keyboard?.on("keydown-MINUS", () => {
      camera.setZoom(Phaser.Math.Clamp(camera.zoom - 0.2, LabScene.MIN_ZOOM, LabScene.MAX_ZOOM));
    });
  }

  private resetCamera(): void {
    const worldWidth = this.bg.getWorldWidth?.() ?? 512;
    const worldHeight = this.bg.getWorldHeight?.() ?? 320;
    const padX = 28;
    const padTop = 82;
    const padBottom = 28;
    const paddedWidth = worldWidth + padX * 2;
    const paddedHeight = worldHeight + padTop + padBottom;
    const viewportWidth = Math.max(this.scale.width, 1);
    const viewportHeight = Math.max(this.scale.height, 1);
    const fitZoom = Math.min(viewportWidth / paddedWidth, viewportHeight / paddedHeight);

    this.cameras.main.setBounds(
      -padX,
      -padTop,
      paddedWidth,
      paddedHeight,
    );
    this.cameras.main.setZoom(Phaser.Math.Clamp(fitZoom, LabScene.MIN_ZOOM, LabScene.MAX_ZOOM));
    this.cameras.main.centerOn(worldWidth / 2, (worldHeight - padTop + padBottom) / 2);
  }

  private cleanup(): void {
    this.scale.off(Phaser.Scale.Events.RESIZE, this.resetCamera, this);
    for (const u of this.unsubs) u();
    this.unsubs = [];
    for (const a of this.agents.values()) a.destroy();
    this.agents.clear();
    this.roomLabels.clear();
  }

  private getScenario(): ScenarioEntry | null {
    return this.runsStore?.getScenario(this.store.scenarioId ?? undefined) ?? null;
  }

  private rebuildAll(world: WorldState): void {
    this.bgLayer.removeAll(true);
    this.labelLayer.removeAll(true);

    const currentIds = new Set(Object.keys(world.agents));
    for (const [id, sprite] of this.agents) {
      if (!currentIds.has(id)) {
        sprite.destroy();
        this.agents.delete(id);
      }
    }
    this.roomLabels.clear();

    const bgObjects = this.bg.render(this, world);
    for (const obj of bgObjects) {
      this.bgLayer.add(obj);
    }

    for (const room of Object.values(world.rooms)) {
      this.createRoomLabel(room);
    }

    for (const agent of Object.values(world.agents)) {
      const existing = this.agents.get(agent.id);
      if (existing) {
        existing.snapTo(this.projectAgent(agent));
        existing.setStatus(agent.status);
        existing.setCarrying(agent.carrying, this.getScenario()?.carryingColors);
      } else {
        this.createAgent(agent);
      }
    }

    const sel = this.store.selectedAgentId;
    if (sel) {
      const selected = this.agents.get(sel);
      if (selected) {
        selected.setSelected(true);
      } else {
        this.store.selectAgent(sel);
      }
    }
  }

  private applyFramePatches(frame: WorldFrame): void {
    const carryColors = this.getScenario()?.carryingColors;
    for (const p of frame.agents) {
      let sprite = this.agents.get(p.id);
      const merged = this.store.world.agents[p.id];
      if (!sprite) {
        if (merged) {
          sprite = this.createAgent(merged);
        } else {
          continue;
        }
      }
      if (p.position && merged) {
        if (p.movement?.kind === "path" && p.movement.path.length > 0) {
          sprite.tweenAlongPath(
            p.movement.path.map((step) => step.pixel),
            p.movement.durationMs,
          );
        } else {
          sprite.tweenTo(this.projectAgent(merged), this.currentTickMs);
        }
      }
      if (p.status) {
        sprite.setStatus(p.status);
      }
      if (Object.prototype.hasOwnProperty.call(p, "carrying")) {
        sprite.setCarrying(p.carrying, carryColors);
      }
    }

    for (const p of frame.rooms) {
      const room = this.store.world.rooms[p.id];
      if (!room) continue;
      if (p.payload || p.name || p.status) {
        this.updateRoomLabel(room);
      }
    }
  }

  private createAgent(agent: Agent): AgentSprite {
    const scenario = this.getScenario();
    const sprite = new AgentSprite(this, agent, {
      useSpriteSheet: this.useSpriteSheet,
      spriteKey: spriteKeyForAgent(agent, scenario) as AgentSpriteKey,
    });
    sprite.snapTo(this.projectAgent(agent));
    sprite.setStatus(agent.status);
    sprite.setCarrying(agent.carrying, scenario?.carryingColors);
    this.agentLayer.add(sprite.container);
    this.agents.set(agent.id, sprite);
    if (this.store.selectedAgentId === agent.id) {
      sprite.setSelected(true);
    }
    return sprite;
  }

  private createRoomLabel(room: Room): void {
    const text = this.add
      .text(this.projectRoomAnchor(room).x, this.projectRoomAnchor(room).y, this.formatRoomLabel(room), {
        fontFamily: "ui-sans-serif, system-ui, sans-serif",
        fontSize: "13px",
        fontStyle: "bold",
        color: "#ffffff",
        align: "center",
        stroke: "#000",
        strokeThickness: 4,
        shadow: {
          offsetX: 1,
          offsetY: 1,
          color: "#000000",
          blur: 3,
          fill: true,
        },
      })
      .setOrigin(0.5, 0.5);
    this.labelLayer.add(text);
    this.roomLabels.set(room.id, text);
  }

  private updateRoomLabel(room: Room): void {
    const text = this.roomLabels.get(room.id);
    if (!text) {
      this.createRoomLabel(room);
      return;
    }
    text.setText(this.formatRoomLabel(room));
    const anchor = this.projectRoomAnchor(room);
    text.setPosition(anchor.x, anchor.y);
  }

  private projectAgent(agent: Agent): PixelCoord {
    return this.bg.projectAgent?.(agent) ?? agent.position.pixel;
  }

  private projectRoomAnchor(room: Room): PixelCoord {
    return this.bg.projectRoomAnchor?.(room) ?? room.anchor;
  }

  private formatRoomLabel(room: Room): string {
    const lines = [room.name];
    if (room.payload) {
      if (room.type === "facility" && Array.isArray(room.payload.tools)) {
        for (const tool of room.payload.tools as string[]) {
          lines.push(`  ${tool}`);
        }
      } else {
        for (const [key, val] of Object.entries(room.payload)) {
          if (typeof val === "number") {
            lines.push(`${key}: ${val}`);
          }
        }
      }
    }
    return lines.join("\n");
  }

  private faceAgentsInConversation(speakerId: string): void {
    const HEARING_PX = 3 * 32;
    const speaker = this.agents.get(speakerId);
    if (!speaker) return;
    const sx = speaker.container.x;
    const sy = speaker.container.y;

    for (const [id, other] of this.agents) {
      if (id === speakerId) continue;
      const dx = other.container.x - sx;
      const dy = other.container.y - sy;
      const dist = Math.sqrt(dx * dx + dy * dy);
      if (dist > HEARING_PX) continue;

      speaker.faceToward({ x: other.container.x, y: other.container.y });
      other.faceToward({ x: sx, y: sy });
    }
  }
}

function rendererForMapKind(kind: WorldStore["mapKind"]): MapBackgroundRenderer {
  return kind === "scitown" ? new TmxBackground() : new ProgrammaticGridBackground();
}
