#!/usr/bin/env bash
# check_mcp_lab_e2e.sh — 最小 MCP Lab 端到端健康检查
# 用法: source ~/.zshrc 2>/dev/null; bash scripts/check_mcp_lab_e2e.sh
# 退出码: 0 = 全部通过, 非0 = 检查失败
set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
NC='\033[0m'

pass()  { echo -e "${GREEN}[PASS]${NC} $*"; }
fail()  { echo -e "${RED}[FAIL]${NC} $*"; exit 1; }

# ── 0. 环境变量预检 ──────────────────────────────────────────────
echo "=== 0. Env check ==="
if [ -z "${DEEPSEEK_API_KEY:-}" ]; then
    echo "  WARNING: DEEPSEEK_API_KEY not set (LLM will fail)"
fi
: "${EA_DEFAULT_CONFIG:?EA_DEFAULT_CONFIG must be set}"
: "${MCP_LITERATURE_TOKEN:?MCP_LITERATURE_TOKEN must be set}"
export NO_PROXY="${NO_PROXY:-localhost,127.0.0.1}"
export no_proxy="${no_proxy:-localhost,127.0.0.1}"
pass "env vars configured"

# ── 1. 端口服务在线 ──────────────────────────────────────────────
echo "=== 1. Service liveness ==="

check_7860() {
    curl -s -o /dev/null --max-time 3 "http://localhost:7860/"
}
check_7861() {
    curl -s -o /dev/null --max-time 3 -X POST "http://localhost:7861/mcp" \
        -H "Content-Type: application/json" \
        -H "Accept: application/json, text/event-stream" \
        -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
}
check_8000() {
    curl -s -o /dev/null --max-time 3 "http://localhost:8000/api/health"
}

check_7860 && pass "port 7860 (Seu_Literatrue)"   || fail "port 7860 not reachable"
check_7861 && pass "port 7861 (Perovskite MCP)"    || fail "port 7861 not reachable"
check_8000 && pass "port 8000 (Agentic-Lab)"       || fail "port 8000 not reachable"

# ── 2. perovskite tools > 2 ───────────────────────────────────────
echo "=== 2. Perovskite tool count ==="

TOOLS_JSON=$(curl -s --max-time 5 -X POST http://localhost:7861/mcp \
    -H "Content-Type: application/json" \
    -H "Accept: application/json, text/event-stream" \
    -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' 2>/dev/null || echo "")

TOOL_COUNT=$(echo "$TOOLS_JSON" | python3 -c "
import json,sys
try:
    # SSE 格式: 行首 data: 后跟 JSON
    for line in sys.stdin.read().splitlines():
        if line.startswith('data:'):
            obj = json.loads(line[5:].strip())
            tools = obj.get('result',{}).get('tools',[])
            print(len(tools))
            break
except: print(0)
" 2>/dev/null <<< "$TOOLS_JSON" || echo "0")

if [ "${TOOL_COUNT:-0}" -gt 2 ]; then
    pass "perovskite tools: ${TOOL_COUNT}"
else
    fail "perovskite tools <= 2 (got ${TOOL_COUNT:-0})"
fi

# ── 3. 创建 run 并验证 tool_called / tool_result ──────────────────
echo "=== 3. E2E: create run + verify events ==="

RUN_RESP=$(curl -s --max-time 10 -X POST http://localhost:8000/api/runs \
    -H "Content-Type: application/json" \
    -d '{"scenarioId":"mcp_lab","initialTask":"第一步必须先调用 health_check 工具检查所有 MCP 服务器状态，然后调用 list_available_tools 查看有哪些工具可用。不要跳过工具调用，不要臆造结果。"}')

RUN_ID=$(echo "$RUN_RESP" | python3 -c "import json,sys; print(json.load(sys.stdin).get('runId',''))" 2>/dev/null || echo "")

if [ -z "$RUN_ID" ]; then
    fail "failed to create run (response: ${RUN_RESP:0:200})"
fi
echo "  runId=${RUN_ID}"

# 等待 run 完成（最长 40 秒）
echo "  waiting for run to complete..."
for i in $(seq 1 40); do
    sleep 1
    STATUS=$(curl -s --max-time 3 "http://localhost:8000/api/runs/${RUN_ID}" \
        | python3 -c "import json,sys; print(json.load(sys.stdin).get('status',''))" 2>/dev/null || echo "")
    case "$STATUS" in
        finished|failed|interrupted) break ;;
    esac
done
echo "  run status: ${STATUS:-unknown}"

# 拉取 events
EVENTS=$(curl -s --max-time 10 "http://localhost:8000/api/events?runId=${RUN_ID}")
TC=$(echo "$EVENTS" | python3 -c "
import json,sys
events = json.load(sys.stdin).get('events',[])
print(sum(1 for e in events if e.get('intent') == 'tool_called'))
")
TR=$(echo "$EVENTS" | python3 -c "
import json,sys
events = json.load(sys.stdin).get('events',[])
print(sum(1 for e in events if e.get('intent') == 'tool_result'))
")

echo "  tool_called=${TC}, tool_result=${TR}"

if [ "${TC:-0}" -gt 0 ] && [ "${TR:-0}" -gt 0 ]; then
    pass "tool_called=${TC}, tool_result=${TR}"
else
    fail "no tool_called/tool_result in events (tc=${TC:-0}, tr=${TR:-0})"
fi

echo ""
echo -e "${GREEN}=== All checks passed ===${NC}"
