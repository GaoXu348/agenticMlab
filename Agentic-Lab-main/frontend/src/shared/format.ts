export function formatTime(iso: string): string {
  if (!iso) return "";
  if (iso.startsWith("tick ")) return iso;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(11, 19);
  return d.toTimeString().slice(0, 8);
}

export function shortType(type: string): string {
  if (type === "agent.message") return "消息";
  if (type === "agent.moved") return "移动";
  if (type === "agent.tool_called") return "工具调用";
  if (type === "agent.tool_result") return "工具结果";
  if (type === "agent.tool_rejected") return "调用被拒";
  if (type === "intent.rejected") return "拒绝";
  if (type.startsWith("agent.")) return type.slice("agent.".length);
  return type;
}

export function logCssClass(type: string): string {
  if (type.startsWith("agent.")) return "log-agent";
  if (type === "intent.rejected") return "log-intent-rejected";
  if (type.startsWith("system.") || type.startsWith("runtime.")) return "log-system";
  return "log-default";
}
