import type Phaser from "phaser";
import type { Agent, PixelCoord, Room, RoomBounds, WorldState } from "../domain/types";

export interface MapBackgroundRenderer {
  /**
   * Render static background (fill + grid + room rectangles) into the scene.
   * Returned objects are owned by the caller (added to a background container).
   * Room labels and dynamic payload text are NOT this renderer's job — LabScene
   * draws those separately so they can be cheaply updated on each frame.
   */
  render(scene: Phaser.Scene, world: WorldState): Phaser.GameObjects.GameObject[];

  /**
   * Optional: return world width in pixels for camera centering
   */
  getWorldWidth?(): number;

  /**
   * Optional: return world height in pixels for camera centering
   */
  getWorldHeight?(): number;

  /**
   * Optional visual projection. Backends can keep a compact logical grid while
   * a renderer places the same world entities onto a larger authored map.
   */
  projectAgent?(agent: Agent): PixelCoord;
  projectRoomAnchor?(room: Room): PixelCoord;
  projectRoomBounds?(room: Room): RoomBounds;
}
