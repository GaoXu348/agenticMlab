import Phaser from "phaser";

import { RunController } from "./app/run_controller";
import { BACKEND_HTTP, BACKEND_WS } from "./env";
import { HttpClient } from "./net/http";
import { RunsApi } from "./net/runs";
import { ProgrammaticGridBackground } from "./render/ProgrammaticGridBackground";
import { BootScene } from "./scenes/BootScene";
import { LabScene } from "./scenes/LabScene";
import { RunsStore } from "./store/RunsStore";
import { WorldStore } from "./store/WorldStore";
import { wireControls } from "./ui/controls";

function bootstrap(): void {
  const worldStore = new WorldStore();
  const http = new HttpClient(BACKEND_HTTP);
  const runsApi = new RunsApi(BACKEND_HTTP);
  const runsStore = new RunsStore(runsApi);

  // Controller listens for selection changes and orchestrates WS / preview.
  new RunController({
    runsStore,
    worldStore,
    http,
    runsApi,
    wsBaseUrl: BACKEND_WS,
  });

  const topbarEl = document.getElementById("topbar");
  const transportEl = document.getElementById("transport");
  const sidebarEl = document.getElementById("runs-sidebar");
  const rightpanelEl = document.getElementById("rightpanel");
  const gameEl = document.getElementById("game");
  if (!topbarEl || !transportEl || !sidebarEl || !rightpanelEl || !gameEl) {
    throw new Error("[main] required DOM nodes missing");
  }

  wireControls(
    {
      topbar: topbarEl,
      transport: transportEl,
      sidebar: sidebarEl,
      rightpanel: rightpanelEl,
    },
    worldStore,
    runsStore,
    http,
  );

  const game = new Phaser.Game({
    type: Phaser.AUTO,
    parent: "game",
    width: gameEl.clientWidth,
    height: gameEl.clientHeight,
    backgroundColor: "#0d1116",
    pixelArt: true,
    scale: {
      mode: Phaser.Scale.RESIZE,
    },
    scene: [BootScene, LabScene],
  });
  game.registry.set("__store", worldStore);
  game.registry.set("__runsStore", runsStore);
  game.registry.set("__bg", new ProgrammaticGridBackground());

  // Heartbeat poll just so the topbar dot reflects backend liveness even
  // before the user has selected a run.
  void http.health().catch(() => undefined);

  runsStore.startPolling();

  window.addEventListener("beforeunload", () => {
    runsStore.stopPolling();
  });
}

bootstrap();
