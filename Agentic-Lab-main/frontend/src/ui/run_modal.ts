import type { RunsStore } from "../store/RunsStore";

interface RunModalInput {
  scenarioId: string;
  label: string | null;
  initialTask: string | null;
}

interface RunModalOptions {
  onSubmit(input: RunModalInput): Promise<{ ok: boolean; error?: string }>;
  runsStore: RunsStore;
}

export function openRunModal(opts: RunModalOptions): void {
  const scenarios = opts.runsStore.scenarios;

  const overlay = document.createElement("div");
  overlay.className = "modal-overlay";

  const dialog = document.createElement("div");
  dialog.className = "modal-dialog";
  dialog.setAttribute("role", "dialog");
  dialog.setAttribute("aria-modal", "true");

  const title = document.createElement("h3");
  title.className = "modal-title";
  title.textContent = "新建 run";

  const form = document.createElement("form");
  form.className = "modal-form";

  const scenarioRow = labeledSelect("Scenario", scenarios);

  const labelRow = document.createElement("label");
  labelRow.className = "modal-row";
  const labelText = document.createElement("span");
  labelText.textContent = "Label（可选）";
  const labelInput = document.createElement("input");
  labelInput.type = "text";
  labelInput.maxLength = 60;
  labelInput.placeholder = "便于以后辨认这个 run";
  labelRow.append(labelText, labelInput);

  const taskRow = document.createElement("label");
  taskRow.className = "modal-row";
  const taskText = document.createElement("span");
  taskText.textContent = "初始任务（发给所有 agent 的第一条消息）";
  const taskInput = document.createElement("textarea");
  taskInput.rows = 2;
  taskRow.append(taskText, taskInput);

  function syncScenarioDependents(): void {
    const scenarioId = scenarioRow.select.value;
    const scenario = scenarios.find((s) => s.id === scenarioId);
    const defaultTask = scenario?.defaultTask ?? null;
    if (defaultTask) {
      taskInput.value = defaultTask;
      taskInput.disabled = false;
      taskInput.placeholder = "";
    } else {
      taskInput.value = "";
      taskInput.disabled = true;
      taskInput.placeholder = "此场景不需要初始任务";
    }
  }

  syncScenarioDependents();
  scenarioRow.select.addEventListener("change", syncScenarioDependents);

  const errorBar = document.createElement("div");
  errorBar.className = "modal-error";
  errorBar.style.display = "none";

  const actions = document.createElement("div");
  actions.className = "modal-actions";

  const cancelBtn = document.createElement("button");
  cancelBtn.type = "button";
  cancelBtn.className = "modal-btn modal-btn--secondary";
  cancelBtn.textContent = "取消";

  const submitBtn = document.createElement("button");
  submitBtn.type = "submit";
  submitBtn.className = "modal-btn modal-btn--primary";
  submitBtn.textContent = "创建并启动";

  actions.append(cancelBtn, submitBtn);

  form.append(scenarioRow.row, labelRow, taskRow, errorBar, actions);
  dialog.append(title, form);
  overlay.appendChild(dialog);
  document.body.appendChild(overlay);

  function close(): void {
    document.body.removeChild(overlay);
    document.removeEventListener("keydown", onKey);
  }

  function onKey(e: KeyboardEvent): void {
    if (e.key === "Escape") close();
  }
  document.addEventListener("keydown", onKey);

  cancelBtn.addEventListener("click", close);
  overlay.addEventListener("click", (e) => {
    if (e.target === overlay) close();
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    submitBtn.disabled = true;
    cancelBtn.disabled = true;
    errorBar.style.display = "none";
    const input: RunModalInput = {
      scenarioId: scenarioRow.select.value,
      label: labelInput.value.trim() || null,
      initialTask: taskInput.value.trim() || null,
    };
    const res = await opts.onSubmit(input);
    if (res.ok) {
      close();
    } else {
      errorBar.textContent = res.error || "提交失败";
      errorBar.style.display = "block";
      submitBtn.disabled = false;
      cancelBtn.disabled = false;
    }
  });

  scenarioRow.select.focus();
}

function labeledSelect(
  label: string,
  options: { id: string; label: string }[],
): { row: HTMLLabelElement; select: HTMLSelectElement } {
  const row = document.createElement("label");
  row.className = "modal-row";
  const text = document.createElement("span");
  text.textContent = label;
  const select = document.createElement("select");
  for (const o of options) {
    const opt = document.createElement("option");
    opt.value = o.id;
    opt.textContent = o.label;
    select.appendChild(opt);
  }
  row.append(text, select);
  return { row, select };
}
