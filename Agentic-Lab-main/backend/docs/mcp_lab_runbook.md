# MCP Lab 本地运行手册

本手册覆盖从零启动 MCP Lab 场景到完成端到端验收的全流程。

## 前置依赖

- PostgreSQL 5432（数据库 `lab`，用户 `lab:lab`）
- Redis 6379
- Python >= 3.12
- DeepSeek API key（或其他 litellm 兼容 LLM）

## 1. 必要环境变量

```bash
# LLM 配置
export DEEPSEEK_API_KEY="sk-your-deepseek-key"
export EA_DEFAULT_CONFIG="./Agentic-Lab-main/backend/easyagent.yaml"
export LITELLM_MODEL="deepseek-chat"

# MCP 鉴权
export MCP_LITERATURE_TOKEN="lit-demo-token"

# 防代理劫持（本机有代理时必须设置）
export NO_PROXY="localhost,127.0.0.1"
export no_proxy="localhost,127.0.0.1"
```

## 2. 三服务启动顺序

以下命令在不同的终端窗口执行，或每个命令后加 `&` 放后台。

### 2.1 文献检索 MCP（端口 7860）

```bash
cd ./agenticMlab/Seu_Literatrue
MCP_TRANSPORT=http MCP_AUTH_TOKEN=lit-demo-token MCP_PORT=7860 \
  NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1 \
  python server.py
```

健康检查：

```bash
curl -s http://localhost:7860/ | python3 -m json.tool
# 预期: {"status":"ok","service":"literature-mcp","mcp_endpoint":"/mcp"}
```

### 2.2 钙钛矿计算 MCP（端口 7861）

```bash
cd ./agenticMlab/perovskite-mcp-pipeline
PYTHONPATH=src NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1 \
  python run_http.py
```

验证工具注册：

```bash
curl -s -X POST http://localhost:7861/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
# 预期: tools 列表含 goldschmidt_tolerance_factor, octahedral_factor 等
```

### 2.3 Agentic-Lab 后端（端口 8000）

```bash
cd ./agenticMlab/Agentic-Lab-main/backend
EA_DEFAULT_CONFIG="$PWD/easyagent.yaml" \
  LITELLM_MODEL=deepseek-chat \
  MCP_LITERATURE_TOKEN=lit-demo-token \
  NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1 \
  python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --log-level info
```

等待日志出现：

```
INFO app.main: Lab backend ready on 0.0.0.0:8000
```

## 3. 最小验收

### 验收 1：health_check + list_available_tools

```bash
# 创建 run
RUN_ID=$(curl -s -X POST http://localhost:8000/api/runs \
  -H "Content-Type: application/json" \
  -d '{"scenarioId":"mcp_lab","initialTask":"第一步必须先调用 health_check 工具检查所有 MCP 服务器状态，然后调用 list_available_tools 查看有哪些工具可用。不要跳过工具调用。"}' \
  | python3 -c "import json,sys; print(json.load(sys.stdin)['runId'])")

echo "Run: $RUN_ID"

# 等待 25 秒
sleep 25

# 拉取 events 并验证 tool_called / tool_result
curl -s "http://localhost:8000/api/events?runId=$RUN_ID" | python3 -c "
import json,sys
data = json.load(sys.stdin)
events = data.get('events',[])
tc = sum(1 for e in events if e.get('intent') == 'tool_called')
tr = sum(1 for e in events if e.get('intent') == 'tool_result')
print(f'tool_called={tc} tool_result={tr}')
assert tc > 0, 'FAIL: no tool_called'
assert tr > 0, 'FAIL: no tool_result'
print('PASS')
"
```

### 验收 2：钙钛矿计算工具真实执行

```bash
curl -s -X POST http://localhost:8000/api/runs \
  -H "Content-Type: application/json" \
  -d '{"scenarioId":"mcp_lab","initialTask":"直接调用 goldschmidt_tolerance_factor 工具。参数：r_a=1.67 r_b=1.19 r_x=2.2。不要先调用 list_available_tools 或 health_check。"}' \
  | python3 -c "import json,sys; print('Run:', json.load(sys.stdin)['runId'])"
# 等待 25 秒后检查 events 中有 goldschmidt_tolerance_factor 的 tool_called + tool_result
```

## 4. 常见问题

| 现象 | 原因 | 解决 |
|------|------|------|
| `LLM call failed` 日志刷屏 | `completion_cost` 崩溃（litellm 模型未映射） | 已在 litellm_model.py 加 try/except + warning |
| 无 tool_called 事件 | agent 未加入 world agents | 已在 mcp_lab/scenario.py `_world_factory` 添加 assistant |
| MCP connection error | 代理拦截 localhost 请求 | 设置 `NO_PROXY=localhost,127.0.0.1` |
| 模型名不匹配 | `.env` 中 `LITELLM_MODEL=gpt-4o-mini` 但 YAML 只定义 `deepseek-chat` | 导出 `LITELLM_MODEL=deepseek-chat` 覆盖 |
