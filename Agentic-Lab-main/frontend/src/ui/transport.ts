import { SPEED_PRESETS } from "../config/world";
import type { TransportState, WorldStore } from "../store/WorldStore";

export interface TransportHandles {
  update(t: TransportState): void;
}

const SPEED_LABELS: Record<number, string> = {
  200: "2x",
  400: "1x",
  800: "0.5x",
  1600: "0.25x",
};

export function renderTransport(
  host: HTMLElement,
  store: WorldStore,
): TransportHandles {
  host.innerHTML = "";
  host.classList.add("transport");

  const jumpStart = mkBtn("⏮", "回到开始 (Home)");
  const stepBack = mkBtn("◀", "上一帧 (←)");
  const playPause = mkBtn("▶", "播放 (空格)");
  const stepFwd = mkBtn("▶|", "下一帧 (→)");
  const jumpLatest = mkBtn("⏭", "跳到直播 (End)");

  const slider = document.createElement("input");
  slider.type = "range";
  slider.min = "-1";
  slider.max = "-1";
  slider.value = "-1";
  slider.step = "1";
  slider.className = "transport-slider";
  slider.disabled = true;

  const counter = document.createElement("span");
  counter.className = "transport-counter";

  const indicator = document.createElement("span");
  indicator.className = "transport-mode";

  // Speed selector
  const speedSelect = document.createElement("select");
  speedSelect.className = "transport-speed";
  speedSelect.title = "播放速度";
  for (const ms of SPEED_PRESETS) {
    const opt = document.createElement("option");
    opt.value = String(ms);
    opt.textContent = SPEED_LABELS[ms] ?? `${ms}ms`;
    if (ms === store.tickIntervalMs) opt.selected = true;
    speedSelect.appendChild(opt);
  }
  speedSelect.addEventListener("change", () => {
    const ms = Number(speedSelect.value);
    store.setTickIntervalMs(ms);
    // Restart autoplay with new speed if currently playing
    if (store.playing) {
      store.stopAutoPlay();
      store.startAutoPlay();
    }
  });

  host.append(
    jumpStart,
    stepBack,
    playPause,
    stepFwd,
    jumpLatest,
    slider,
    counter,
    speedSelect,
    indicator,
  );

  jumpStart.addEventListener("click", () => store.jumpToStart());
  stepBack.addEventListener("click", () => store.stepBackward());
  playPause.addEventListener("click", () => store.toggleAutoPlay());
  stepFwd.addEventListener("click", () => store.stepForward());
  jumpLatest.addEventListener("click", () => store.jumpToLatest());

  slider.addEventListener("input", () => {
    const idx = Number(slider.value);
    if (Number.isFinite(idx)) store.seekTo(idx);
  });

  function update(t: TransportState): void {
    // Slider range: -1 (baseline) to bufferLength-1 (latest buffered frame).
    slider.min = "-1";
    slider.max = String(Math.max(-1, t.bufferLength - 1));
    slider.value = String(t.displayedFrameIdx);
    slider.disabled = t.bufferLength === 0;

    counter.textContent = `事件 ${t.displayedFrameIdx + 1} / ${t.bufferLength}`;

    const atLatest = t.displayedFrameIdx >= t.bufferLength - 1;
    const atStart = t.displayedFrameIdx <= -1;

    jumpStart.disabled = atStart;
    stepBack.disabled = atStart;
    stepFwd.disabled = atLatest;
    jumpLatest.disabled = atLatest && t.mode === "live";
    playPause.disabled = t.bufferLength === 0;

    playPause.textContent = t.playing ? "⏸" : "▶";
    playPause.title = t.playing ? "暂停回放 (空格)" : "播放 (空格)";

    indicator.classList.remove("transport-mode--live", "transport-mode--paused");
    if (t.mode === "live" && atLatest) {
      indicator.classList.add("transport-mode--live");
      indicator.textContent = "● LIVE";
      indicator.title = "直播中";
    } else {
      indicator.classList.add("transport-mode--paused");
      const behind = t.bufferLength - 1 - t.displayedFrameIdx;
      indicator.textContent = behind > 0 ? `⏸ 落后 ${behind} 帧` : "⏸ 暂停";
      indicator.title = behind > 0 ? `回放中，落后最新 ${behind} 帧` : "回放暂停";
    }
  }

  update(store.getTransportState());
  return { update };
}

function mkBtn(label: string, title: string): HTMLButtonElement {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = label;
  b.title = title;
  b.className = "transport-btn";
  return b;
}
