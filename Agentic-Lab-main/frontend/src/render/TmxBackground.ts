import Phaser from "phaser";
import type { Agent, PixelCoord, Room, RoomBounds, WorldState } from "../domain/types";
import type { MapBackgroundRenderer } from "./MapBackgroundRenderer";

export const SCITOWN_MAP_KEY = "scitown-map";
export const SCITOWN_MAP_PATH = "/maps/scitown.phaser.json";

const MAP_WIDTH_PX = 2560;
const MAP_HEIGHT_PX = 1600;

const RENDER_LAYERS = [
  "floor",
  "blanket",
  "Wall",
  "building",
  "plant",
  "staff1",
  "staff",
  "staff0",
  "Window",
];

export class TmxBackground implements MapBackgroundRenderer {
  getWorldWidth(): number {
    return MAP_WIDTH_PX;
  }

  getWorldHeight(): number {
    return MAP_HEIGHT_PX;
  }

  render(scene: Phaser.Scene, world: WorldState): Phaser.GameObjects.GameObject[] {
    const map = scene.make.tilemap({ key: SCITOWN_MAP_KEY });
    const tilesets: Phaser.Tilemaps.Tileset[] = [];

    for (const tsData of map.tilesets) {
      const ts = map.addTilesetImage(tsData.name, tsData.name);
      if (ts) tilesets.push(ts);
    }

    const out: Phaser.GameObjects.GameObject[] = [];
    for (const name of RENDER_LAYERS) {
      const layer = map.createLayer(name, tilesets);
      if (layer) {
        layer.setDepth(RENDER_LAYERS.indexOf(name));
        out.push(layer);
      }
    }

    for (const room of Object.values(world.rooms)) {
      const bounds = this.projectRoomBounds(room);
      const marker = scene.add.graphics();
      if (room.type === "facility") {
        marker.fillStyle(0xf0a030, 0.1);
        marker.fillRoundedRect(bounds.x, bounds.y, bounds.width, bounds.height, 6);
        marker.lineStyle(2, 0xf0a030, 0.6);
        marker.strokeRoundedRect(bounds.x, bounds.y, bounds.width, bounds.height, 6);
      } else {
        marker.fillStyle(0x4ea7ff, 0.06);
        marker.fillRoundedRect(bounds.x, bounds.y, bounds.width, bounds.height, 6);
        marker.lineStyle(1, 0x4ea7ff, 0.35);
        marker.strokeRoundedRect(bounds.x, bounds.y, bounds.width, bounds.height, 6);
      }
      marker.setDepth(98);
      out.push(marker);
    }

    return out;
  }

  projectAgent(agent: Agent): PixelCoord {
    return agent.position.pixel;
  }

  projectRoomAnchor(room: Room): PixelCoord {
    return room.anchor;
  }

  projectRoomBounds(room: Room): RoomBounds {
    return room.bounds;
  }
}
