import Phaser from "phaser";
import { DemoBootScene } from "./scenes/DemoBootScene";
import { DemoScene } from "./scenes/DemoScene";

const game = new Phaser.Game({
  type: Phaser.AUTO,
  parent: "game",
  width: 1280,
  height: 800,
  backgroundColor: "#0d1116",
  pixelArt: true,
  scale: {
    mode: Phaser.Scale.FIT,
    autoCenter: Phaser.Scale.CENTER_BOTH,
  },
  scene: [DemoBootScene, DemoScene],
});

export default game;
