import type { Run, RunStatus } from "../domain/runs";
import { isLive, isTerminal } from "../domain/runs";
import type { RunsStore } from "../store/RunsStore";
import { openRunModal } from "./run_modal";

const STATUS_LABELS: Record<RunStatus, string> = {
  pending: "待启动",
  running: "运行中",
  paused: "已暂停",
  finished: "已结束",
  failed: "失败",
  interrupted: "已中断",
};

export function renderSidebar(
  host: HTMLElement,
  runsStore: RunsStore,
): void {
  host.innerHTML = "";
  host.classList.add("sidebar");

  const header = document.createElement("div");
  header.className = "sidebar-header";

  const title = document.createElement("div");
  title.className = "sidebar-title";
  title.textContent = "演进";

  const newBtn = document.createElement("button");
  newBtn.type = "button";
  newBtn.className = "sidebar-new-btn";
  newBtn.textContent = "+ 新建";
  newBtn.title = "创建一个新 run";
  newBtn.addEventListener("click", () => {
    openRunModal({
      runsStore,
      onSubmit: async (input) => {
        try {
          await runsStore.createRun(input);
          return { ok: true };
        } catch (err) {
          const msg = err instanceof Error ? err.message : String(err);
          return { ok: false, error: msg };
        }
      },
    });
  });

  const refreshBtn = document.createElement("button");
  refreshBtn.type = "button";
  refreshBtn.className = "sidebar-refresh-btn";
  refreshBtn.textContent = "↻";
  refreshBtn.title = "刷新列表";
  refreshBtn.addEventListener("click", () => void runsStore.loadAll());

  header.append(title, newBtn, refreshBtn);

  const errorBar = document.createElement("div");
  errorBar.className = "sidebar-error";
  errorBar.style.display = "none";

  const list = document.createElement("ul");
  list.className = "sidebar-list";

  const empty = document.createElement("div");
  empty.className = "sidebar-empty";
  empty.textContent = "还没有 run。点击「+ 新建」开始。";

  host.append(header, errorBar, empty, list);

  function rebuild(runs: Run[]): void {
    list.innerHTML = "";
    if (runs.length === 0) {
      empty.style.display = "block";
      list.style.display = "none";
      return;
    }
    empty.style.display = "none";
    list.style.display = "block";

    for (const run of runs) {
      list.appendChild(buildRow(run, runsStore));
    }
    highlight(runsStore.selectedRunId);
  }

  function highlight(selectedRunId: string | null): void {
    for (const li of Array.from(list.children) as HTMLLIElement[]) {
      const id = li.dataset["runId"];
      li.classList.toggle("sidebar-row--selected", id === selectedRunId);
    }
  }

  runsStore.on("runsList", rebuild);
  runsStore.on("selection", (sel) => highlight(sel.runId));
  runsStore.on("error", (msg) => {
    errorBar.textContent = msg;
    errorBar.style.display = "block";
    window.setTimeout(() => {
      errorBar.style.display = "none";
    }, 4000);
  });

  rebuild(runsStore.runs);
}

function buildRow(run: Run, store: RunsStore): HTMLLIElement {
  const li = document.createElement("li");
  li.className = `sidebar-row sidebar-row--${run.status}`;
  li.dataset["runId"] = run.runId;

  const dot = document.createElement("span");
  dot.className = `sidebar-dot sidebar-dot--${run.status}`;
  dot.title = STATUS_LABELS[run.status];

  const main = document.createElement("div");
  main.className = "sidebar-row-main";

  const titleLine = document.createElement("div");
  titleLine.className = "sidebar-row-title";
  titleLine.textContent = run.label || shortId(run.runId);
  titleLine.title = run.runId;

  const meta = document.createElement("div");
  meta.className = "sidebar-row-meta";
  const ago = relativeTime(run.createdAt);
  const frame = document.createElement("span");
  frame.textContent = `frame ${run.frameCount}`;
  const time = document.createElement("span");
  time.textContent = ago;
  const status = document.createElement("span");
  status.textContent = STATUS_LABELS[run.status];
  meta.append(frame, time, status);

  main.append(titleLine, meta);

  const actions = document.createElement("div");
  actions.className = "sidebar-row-actions";

  if (isLive(run.status)) {
    const stopBtn = mkActionButton("停止", "停止此 run");
    stopBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      void store.stopRun(run.runId);
    });
    actions.append(stopBtn);
  }

  const deleteBtn = mkActionButton("删除", "");
  deleteBtn.classList.add("sidebar-action-delete");
  if (isLive(run.status)) {
    deleteBtn.disabled = true;
    deleteBtn.title = "请先停止";
  } else {
    deleteBtn.title = "删除此 run（不可恢复）";
  }
  deleteBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    if (deleteBtn.disabled) return;
    if (!window.confirm(`确认删除 ${run.label || run.runId}？此操作不可撤销。`)) {
      return;
    }
    void store.deleteRun(run.runId);
  });
  actions.append(deleteBtn);

  li.append(dot, main, actions);
  li.addEventListener("click", () => {
    const mode = isTerminal(run.status) ? "preview" : "active";
    store.select(run.runId, mode);
  });
  return li;
}

function mkActionButton(label: string, title: string): HTMLButtonElement {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "sidebar-action";
  b.textContent = label;
  b.title = title;
  return b;
}

function shortId(runId: string): string {
  if (runId.length <= 14) return runId;
  return runId.slice(0, 4) + "…" + runId.slice(-6);
}

function relativeTime(iso: string | null): string {
  if (!iso) return "未知";
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return iso;
  const delta = Math.max(0, Date.now() - t);
  const sec = Math.floor(delta / 1000);
  if (sec < 60) return `${sec}s 前`;
  const min = Math.floor(sec / 60);
  if (min < 60) return `${min}m 前`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr}h 前`;
  const day = Math.floor(hr / 24);
  return `${day}d 前`;
}
