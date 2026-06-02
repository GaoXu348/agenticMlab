import Phaser from "phaser";

import type { Agent, AgentStatus, PixelCoord } from "../domain/types";
import { tintForAgentStatus, hexStringToInt } from "./colors";

const BODY_RADIUS = 10;
const NAME_OFFSET_Y = -36;
const CARRYING_OFFSET = { x: 9, y: -24 };
const BUBBLE_OFFSET_Y = -44;
const BUBBLE_MIN_DISPLAY_MS = 2000;
const BUBBLE_FADE_MS = 500;
const BUBBLE_MAX_QUEUE = 5;
const HIT_TILE = 32;
const SPRITE_SCALE = 1.5;
type SpriteDir = "right" | "up" | "left" | "down";

export interface AgentSpriteOptions {
  useSpriteSheet: boolean;
  spriteKey: string;
}

export class AgentSprite {
  readonly container: Phaser.GameObjects.Container;
  private body: Phaser.GameObjects.Sprite | Phaser.GameObjects.Arc;
  private nameLabel: Phaser.GameObjects.Text;
  private carryIcon: Phaser.GameObjects.Arc;
  private activeTween: Phaser.Tweens.Tween | null = null;
  private currentStatus: AgentStatus;
  private fallback: boolean;
  private spriteKey: string;
  private dir: SpriteDir = "down";
  private bubbleContainer: Phaser.GameObjects.Container | null = null;
  private bubbleTimer: Phaser.Time.TimerEvent | null = null;
  private bubbleQueue: string[] = [];
  private bubbleShownAt = 0;
  private glowRing: Phaser.GameObjects.Arc | null = null;

  constructor(scene: Phaser.Scene, agent: Agent, opts: AgentSpriteOptions) {
    this.currentStatus = agent.status;
    this.spriteKey = opts.spriteKey;
    const px = agent.position.pixel;
    this.container = scene.add.container(px.x, px.y);
    this.fallback = !opts.useSpriteSheet || !scene.textures.exists(opts.spriteKey);

    if (this.fallback) {
      const arc = scene.add.circle(0, 0, BODY_RADIUS, tintForAgentStatus(agent.status));
      arc.setStrokeStyle(2, 0x000000, 0.6);
      this.body = arc;
    } else {
      const spr = scene.add.sprite(0, 0, opts.spriteKey, 0);
      spr.setOrigin(0.5, 1);
      spr.setScale(SPRITE_SCALE);
      spr.play(`${opts.spriteKey}-idle-${this.dir}`, true);
      this.body = spr;
    }

    this.nameLabel = scene.add
      .text(0, NAME_OFFSET_Y, agent.name, {
        fontFamily: "ui-sans-serif, system-ui, sans-serif",
        fontSize: "10px",
        color: "#ffffff",
        stroke: "#000",
        strokeThickness: 3,
      })
      .setOrigin(0.5, 1);

    this.carryIcon = scene.add.circle(
      CARRYING_OFFSET.x,
      CARRYING_OFFSET.y,
      4,
      0x4ea7ff,
    );
    this.carryIcon.setStrokeStyle(1, 0x000000, 0.6);
    this.carryIcon.setVisible(false);

    this.container.add([this.body, this.nameLabel, this.carryIcon]);
    this.container.setDepth(2);

    this.body.setInteractive(
      new Phaser.Geom.Rectangle(-HIT_TILE / 2, -HIT_TILE / 2, HIT_TILE, HIT_TILE),
      Phaser.Geom.Rectangle.Contains,
    );
    this.body.setData("agentId", agent.id);
    this.body.on("pointerover", () => {
      scene.input.setDefaultCursor("pointer");
    });
    this.body.on("pointerout", () => {
      scene.input.setDefaultCursor("default");
    });
  }

  snapTo(pixel: PixelCoord): void {
    this.killTween();
    this.container.x = pixel.x;
    this.container.y = pixel.y;
    this.playIdle();
  }

  tweenTo(pixel: PixelCoord, durationMs: number): void {
    this.killTween();
    this.dir = directionFromDelta(pixel.x - this.container.x, pixel.y - this.container.y, this.dir);
    if (durationMs <= 0) {
      this.snapTo(pixel);
      return;
    }
    const scene = this.container.scene;
    this.playWalk();
    this.activeTween = scene.tweens.add({
      targets: this.container,
      x: pixel.x,
      y: pixel.y,
      duration: durationMs,
      ease: "Linear",
      onComplete: () => {
        this.activeTween = null;
        this.playIdle();
      },
    });
  }

  tweenAlongPath(path: PixelCoord[], durationMs: number): void {
    this.killTween();
    const points = [
      { x: this.container.x, y: this.container.y },
      ...path,
    ];
    if (points.length < 2 || durationMs <= 0) {
      const last = points[points.length - 1];
      if (last) this.snapTo(last);
      return;
    }

    const distances: number[] = [0];
    for (let i = 1; i < points.length; i += 1) {
      const prev = points[i - 1]!;
      const cur = points[i]!;
      const dx = cur.x - prev.x;
      const dy = cur.y - prev.y;
      distances[i] = distances[i - 1]! + Math.hypot(dx, dy);
    }
    const total = distances[distances.length - 1]!;
    if (total <= 0) {
      this.snapTo(points[points.length - 1]!);
      return;
    }

    const scene = this.container.scene;
    let segmentIdx = 1;
    this.playWalk();
    this.activeTween = scene.tweens.addCounter({
      from: 0,
      to: total,
      duration: durationMs,
      ease: "Linear",
      onUpdate: (tween) => {
        const traveled = tween.getValue() ?? 0;
        while (
          segmentIdx < distances.length - 1 &&
          traveled > distances[segmentIdx]!
        ) {
          segmentIdx += 1;
        }
        const prev = points[segmentIdx - 1]!;
        const cur = points[segmentIdx]!;
        const start = distances[segmentIdx - 1]!;
        const end = distances[segmentIdx]!;
        const local = end === start ? 1 : (traveled - start) / (end - start);
        const x = Phaser.Math.Linear(prev.x, cur.x, local);
        const y = Phaser.Math.Linear(prev.y, cur.y, local);
        this.dir = directionFromDelta(x - this.container.x, y - this.container.y, this.dir);
        this.container.setPosition(x, y);
        this.playWalk();
      },
      onComplete: () => {
        const last = points[points.length - 1]!;
        this.container.setPosition(last.x, last.y);
        this.activeTween = null;
        this.playIdle();
      },
    });
  }

  setStatus(status: AgentStatus): void {
    if (this.currentStatus === status) return;
    this.currentStatus = status;
    if (this.fallback && this.body instanceof Phaser.GameObjects.Arc) {
      this.body.fillColor = tintForAgentStatus(status);
    } else if (!this.fallback && this.body instanceof Phaser.GameObjects.Sprite) {
      this.body.clearTint();
    }
  }

  setCarrying(c: string | null | undefined, colors?: Record<string, string>): void {
    if (c) {
      const hex = colors?.[c];
      this.carryIcon.fillColor = hex ? hexStringToInt(hex) : 0x999999;
      this.carryIcon.setVisible(true);
    } else {
      this.carryIcon.setVisible(false);
    }
  }

  setSelected(selected: boolean): void {
    if (selected && !this.glowRing) {
      const scene = this.container.scene;
      this.glowRing = new Phaser.GameObjects.Arc(scene, 0, 0, BODY_RADIUS + 5);
      this.glowRing.setStrokeStyle(3, 0x4ea7ff, 0.9);
      this.glowRing.setFillStyle(0x4ea7ff, 0.1);
      this.container.addAt(this.glowRing, 0);
    } else if (!selected && this.glowRing) {
      this.glowRing.destroy();
      this.glowRing = null;
    }
  }

  /** Turn to face another pixel position (for conversations). */
  faceToward(target: PixelCoord): void {
    const dx = target.x - this.container.x;
    const dy = target.y - this.container.y;
    const newDir = directionFromDelta(dx, dy, this.dir);
    if (newDir !== this.dir) {
      this.dir = newDir;
      this.playIdle();
    }
  }

  showMessage(message: string): void {
    if (this.bubbleQueue.length >= BUBBLE_MAX_QUEUE) {
      this.bubbleQueue.shift();
    }
    this.bubbleQueue.push(message);

    if (!this.bubbleContainer) {
      this.showNextBubble();
    } else {
      const elapsed = Date.now() - this.bubbleShownAt;
      if (elapsed >= BUBBLE_MIN_DISPLAY_MS) {
        this.dismissAndShowNext();
      }
    }
  }

  private showNextBubble(): void {
    this.destroyBubble();
    const message = this.bubbleQueue.shift();
    if (!message) return;

    const scene = this.container.scene;
    const bubbleCtr = new Phaser.GameObjects.Container(scene, 0, BUBBLE_OFFSET_Y);

    const tempText = scene.make.text({ x: 0, y: 0, text: message, style: {
      fontFamily: "ui-sans-serif, system-ui, sans-serif",
      fontSize: "11px",
      color: "#000000",
      wordWrap: { width: 120 },
    }, add: false });
    const textWidth = tempText.width;
    const textHeight = tempText.height;
    tempText.destroy();

    const padding = 8;
    const bubbleWidth = textWidth + padding * 2;
    const bubbleHeight = textHeight + padding * 2;
    const cornerRadius = 6;

    const bubble = new Phaser.GameObjects.Graphics(scene);

    bubble.fillStyle(0x000000, 0.2);
    bubble.fillRoundedRect(
      -bubbleWidth / 2 + 2,
      -bubbleHeight + 2,
      bubbleWidth,
      bubbleHeight,
      cornerRadius
    );

    bubble.fillStyle(0xffffff, 0.95);
    bubble.fillRoundedRect(
      -bubbleWidth / 2,
      -bubbleHeight,
      bubbleWidth,
      bubbleHeight,
      cornerRadius
    );

    bubble.lineStyle(2, 0x333333, 0.3);
    bubble.strokeRoundedRect(
      -bubbleWidth / 2,
      -bubbleHeight,
      bubbleWidth,
      bubbleHeight,
      cornerRadius
    );

    bubble.fillStyle(0xffffff, 0.95);
    bubble.fillTriangle(-4, -2, 4, -2, 0, 4);
    bubble.lineStyle(2, 0x333333, 0.3);
    bubble.strokeTriangle(-4, -2, 4, -2, 0, 4);

    const text = new Phaser.GameObjects.Text(scene, 0, -bubbleHeight / 2, message, {
      fontFamily: "ui-sans-serif, system-ui, sans-serif",
      fontSize: "11px",
      color: "#000000",
      align: "center",
      wordWrap: { width: 120 },
    }).setOrigin(0.5, 0.5);

    bubbleCtr.add([bubble, text]);
    this.container.add(bubbleCtr);
    this.bubbleContainer = bubbleCtr;
    this.bubbleShownAt = Date.now();

    bubbleCtr.setAlpha(0);
    scene.tweens.add({
      targets: bubbleCtr,
      alpha: 1,
      duration: 200,
      ease: "Cubic.Out",
    });

    this.bubbleTimer = scene.time.delayedCall(BUBBLE_MIN_DISPLAY_MS, () => {
      this.dismissAndShowNext();
    });
  }

  private dismissAndShowNext(): void {
    if (!this.bubbleContainer) {
      this.showNextBubble();
      return;
    }
    const scene = this.container.scene;
    const ctr = this.bubbleContainer;

    if (this.bubbleTimer) {
      this.bubbleTimer.remove();
      this.bubbleTimer = null;
    }

    if (this.bubbleQueue.length > 0) {
      scene.tweens.add({
        targets: ctr,
        alpha: 0,
        duration: 150,
        ease: "Cubic.In",
        onComplete: () => {
          if (this.bubbleContainer === ctr) {
            this.destroyBubble();
          }
          this.showNextBubble();
        },
      });
    } else {
      scene.tweens.add({
        targets: ctr,
        alpha: 0,
        duration: BUBBLE_FADE_MS,
        ease: "Cubic.In",
        onComplete: () => {
          if (this.bubbleContainer === ctr) {
            this.destroyBubble();
          }
        },
      });
    }
  }

  private clearBubble(): void {
    this.bubbleQueue.length = 0;
    this.destroyBubble();
  }

  private destroyBubble(): void {
    if (this.bubbleTimer) {
      this.bubbleTimer.remove();
      this.bubbleTimer = null;
    }
    if (this.bubbleContainer) {
      this.bubbleContainer.destroy(true);
      this.bubbleContainer = null;
    }
  }

  destroy(): void {
    this.killTween();
    this.clearBubble();
    if (this.glowRing) {
      this.glowRing.destroy();
      this.glowRing = null;
    }
    this.container.destroy(true);
  }

  private killTween(): void {
    if (this.activeTween) {
      this.activeTween.stop();
      this.activeTween = null;
    }
  }

  private playWalk(): void {
    if (!this.fallback && this.body instanceof Phaser.GameObjects.Sprite) {
      this.body.play(`${this.spriteKey}-walk-${this.dir}`, true);
    }
  }

  private playIdle(): void {
    if (!this.fallback && this.body instanceof Phaser.GameObjects.Sprite) {
      this.body.play(`${this.spriteKey}-idle-${this.dir}`, true);
    }
  }
}

function directionFromDelta(dx: number, dy: number, fallback: SpriteDir): SpriteDir {
  if (Math.abs(dx) < 1 && Math.abs(dy) < 1) return fallback;
  if (Math.abs(dx) > Math.abs(dy)) return dx >= 0 ? "right" : "left";
  return dy >= 0 ? "down" : "up";
}
