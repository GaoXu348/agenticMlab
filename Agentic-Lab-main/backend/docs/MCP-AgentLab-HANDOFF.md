# MCP-AgentLab 技术交接文档

> **目标读者**：新加入项目、需要理解系统结构并能独立做增量修改的工程师。
> **最后更新**：2026-06-02
> **覆盖版本**：当前仓库 main 分支

---

## 目录

1. [项目现状总览](#1-项目现状总览)
2. [架构与数据流](#2-架构与数据流)
3. [代码文件地图](#3-代码文件地图)
4. [本次新增与改动清单](#4-本次新增与改动清单)
5. [功能区域说明](#5-功能区域说明)
6. [单步增量开发指南（Task Cards）](#6-单步增量开发指南task-cards)
7. [高频故障与排查手册](#7-高频故障与排查手册)
8. [验收与回归基线](#8-验收与回归基线)
9. [后续迭代路线图](#9-后续迭代路线图)
10. [新同事上手清单](#10-新同事上手清单)
11. [术语表](#11-术语表)
12. [最小文件阅读顺序](#12-最小文件阅读顺序)

---

## 1. 项目现状总览

### 1.1 当前系统做到了什么

| 能力 | 状态 | 说明 |
|------|------|------|
| MCP 工具注册与调用 | **已实现** | 从 `config/mcp_config.json` 读取 MCP server 地址，lazy-init 注册工具，LLM 驱动调用 |
| 工具调用事件流 | **已实现** | `ToolCalledEvent` / `ToolResultEvent` → EventBus → EventSink → pg/redis → 前端展示 |
| 设施绑定工具（wander_chat） | **已实现** | 工具绑定到物理设施，agent 需移动到设施附近才能调用，超距自动拒绝+导航 |
| 多 agent 自主漫游+对话 | **已实现** | 5 个钙钛矿研究 agent 在 Scitown 地图自主移动、对话、使用设施工具 |
| A* 路径导航 | **已实现** | `astar()` 走 walkable grid，agent 可寻路至设施/目标 agent |
| 前端设施标记 | **已实现** | 设施房间橙色高亮+tool 列表显示，`format.ts` 中文标签 |
| 前端 Scitown TMX 地图 | **已实现** | Phaser.js TmxBackground 渲染 2560×1600 像素地图 |
| E2E 验收脚本 | **已实现** | `scripts/check_mcp_lab_e2e.sh` 一键检查三服务+tool 调用 |

### 1.2 已验证链路

```
前端创建 run → TickLoop 驱动 agent.act() → LLM 决策 → 
  ├─ MCP 工具调用 → ToolCalledEvent → MCP server → ToolResultEvent → Speak 返回结果
  └─ 设施工具调用 → proximity check →
       ├─ in-range → ToolCalledEvent → 模拟执行 → ToolResultEvent
       └─ out-of-range → ToolResultEvent([REJECTED]) + set_facility_intent → A* 导航
```

所有事件经 `EventSink.submit_log()` 写入 PostgreSQL，同时发布到 Redis，前端 WebSocket/轮询获取。

### 1.3 当前部署拓扑

```
┌─────────────────────────────────────────────────────┐
│  终端 1: Seu_Literatrue MCP (port 7860)             │
│  cd Seu_Literatrue && python server.py              │
├─────────────────────────────────────────────────────┤
│  终端 2: Perovskite MCP (port 7861)                 │
│  cd perovskite-mcp-pipeline && python run_http.py   │
├─────────────────────────────────────────────────────┤
│  终端 3: Agentic-Lab Backend (port 8000)            │
│  cd backend && uvicorn app.main:app                 │
├─────────────────────────────────────────────────────┤
│  终端 4 (可选): Frontend Dev Server                 │
│  cd frontend && npm run dev                         │
└─────────────────────────────────────────────────────┘
依赖：PostgreSQL (5432) + Redis (6379) 必须在线。
```

---

## 2. 架构与数据流

### 2.1 整体数据流（文字简图）

```
User (前端)
  │ POST /api/runs {scenarioId, initialTask}
  ▼
RunManager.create_run()
  ├─ scenario.world_factory()   → WorldState (含 rooms, agents, facilities)
  ├─ EventSink(world)            → warm Redis, write initial snapshot
  └─ scenario.runner_factory(sink) → TickLoop

TickLoop (asyncio event loop)
  │ for tick in 0..max_ticks:
  │   ProximityGrouper.group(agents) → 按距离聚类
  │   for agent in schedule:
  │     perception = world.observe(agent_id) → SpatialSlice + speech + lab
  │     action = await entity.act(perception)
  │     world.apply(agent_id, action)
  │     sink.submit_log(...) for move/speech events
  │   sink.flush_tick() → commit + snapshot to pg/redis
  ▼
前端 (LabScene)
  └─ WebSocket /api/frames → WorldFrame → Phaser sprites + logs
```

### 2.2 工具调用两条分支

#### 分支 A：MCP Lab（无设施约束）

```
agent.act()
  → _ensure_mcp_ready() (lazy init, 注册 MCP 工具到 ToolManager)
  → LLM 返回 tool_calls
  → _try_mcp_tool(name, args)
     ├─ publish ToolCalledEvent → EventBus → bridge._on_tool_called → sink.submit_log("agent.tool_called")
     ├─ tool.execute(**args) → HTTP 请求 MCP server
     └─ publish ToolResultEvent → EventBus → bridge._on_tool_result → sink.submit_log("agent.tool_result")
  → Speak(result) 返回
```

关键代码：
- lazy init: `app/scenarios/mcp_lab/entity.py:57` `_ensure_mcp_ready()`
- MCP 执行: `app/scenarios/mcp_lab/entity.py:136` `_try_mcp_tool()`
- 事件桥: `app/engine/runs/bridge.py:32-52` `_on_tool_called / _on_tool_result`

#### 分支 B：Wander Chat（设施绑定）

```
agent.act()
  → WanderPlanner.needs_llm_decision() → True
  → _llm_decide()
     → LLM 返回 tool_calls, 其中包含 say / set_intention / wait / facility_tool
     → tc.name ∉ {say, set_intention, wait}
        → _try_facility_tool(name, args, tick, tile)
           ├─ find_facility_for_tool(name) → Facility object
           └─ facility.is_agent_in_range(tile)?
                ├─ YES:
                │   ├─ publish ToolCalledEvent
                │   ├─ _execute_facility_tool_mock() → mock JSON
                │   └─ publish ToolResultEvent
                └─ NO:
                    ├─ publish ToolResultEvent([REJECTED] reason)
                    ├─ planner.set_facility_intent(facility, reason, tile, tick)
                    │   → astar(tile, facility.tile) → AgentIntent(type="go_to_facility", path=...)
                    └─ Speak("我需要先去「XXX」才能使用...")
  → pop_path_step() → MoveToRoom (沿 A* path 移动)
```

关键代码：
- LLM 决策: `app/scenarios/wander_chat/entity.py:128` `_llm_decide()`
- 设施工具执行: `app/scenarios/wander_chat/entity.py:237` `_try_facility_tool()`
- 模拟执行: `app/scenarios/wander_chat/entity.py:324` `_execute_facility_tool_mock()`
- 意图设定: `app/scenarios/wander_chat/planner.py:150` `apply_intention()`
- 设施意图: `app/scenarios/wander_chat/planner.py:205` `set_facility_intent()`

### 2.3 EventBus / EventSink / 事件类型关系

```
Entity.act()
  │
  ├─ await event_bus.publish(ToolCalledEvent(...))
  │     │
  │     ▼ bridge._on_tool_called()
  │       sink.submit_log(intent="tool_called", log_type="agent.tool_called", ...)
  │         │
  │         ▼ Stager → Committer → pg(event_log) + Redis(cache)
  │
  └─ await event_bus.publish(ToolResultEvent(...))
        │
        ▼ bridge._on_tool_result()
          sink.submit_log(intent="tool_result", log_type="agent.tool_result", ...)
```

| 组件 | 位置 | 职责 |
|------|------|------|
| `EventBus` | `EasyAgent-main/easyagent/events/bus.py` | 发布-订阅，解耦 entity 与日志 |
| `bridge.install()` | `app/engine/runs/bridge.py:21` | 把 EventBus 事件翻译为 EventSink 调用 |
| `EventSink` | `app/engine/events/sink.py:19` | 暂存 tick 事件，tick 结束时批量 commit |
| `Stager` | `app/engine/events/stager.py` | 领域事件 → StagedLog 转换 |
| `Committer` | `app/engine/events/committer.py` | 写入 pg，定期 snapshot |
| `RedisCache` | `app/engine/store/redis.py` | 前端 world/frames 的读取缓存 |

---

## 3. 代码文件地图

### 3.1 后端（Backend）

| 文件路径 | 负责人 | 主要功能 | 关键入口函数/类 | 风险 | 常见改动 |
|----------|--------|----------|-----------------|------|----------|
| `app/main.py` | N/A | FastAPI app 启动 | `create_app()` | 低 | 注册路由 |
| `app/config.py` | N/A | 环境变量/配置模型 | `Settings`, `settings()` | 低 | 添加配置项 |
| `app/api/run_routes.py` | N/A | Run CRUD API | `create_run`, `patch_run` | 低 | 新增 run 参数 |
| `app/api/read_routes.py` | N/A | 快照/事件/帧查询 | `snapshot`, `frames`, `events` | 低 | 查询参数调整 |
| `app/api/replay.py` | N/A | 事件→帧聚合 | `group_events_into_frames` | 中 | 帧聚合逻辑 |
| `app/engine/runs/manager.py` | N/A | Run 生命周期管理 | `create_run`, `stop`, `pause` | 高 | 修改启动流程 |
| `app/engine/runs/bridge.py` | N/A | EventBus→EventSink 桥 | `install()` | 中 | 新增事件类型映射 |
| `app/engine/scheduling/tick_loop.py` | N/A | Tick 调度循环 | `TickLoop.run()` | 高 | 调度策略 |
| `app/engine/world.py` | N/A | SimWorld observe/apply | `observe()`, `apply()` | 高 | 感知/动作处理 |
| `app/engine/events/sink.py` | N/A | 事件暂存+提交 | `EventSink.submit_log()` | 中 | 日志格式 |
| `app/engine/events/stager.py` | N/A | 领域事件→StagedLog | `Stager.stage()` | 中 | 新增 log_type |
| `app/engine/space/pathfinding.py` | N/A | A* 寻路 | `astar(origin, target)` | 低 | 寻路算法 |
| `app/engine/space/walkable.py` | N/A | 可行走 tile 查询 | `walkable_tiles()`, `walkable_neighbors()` | 低 | 地图数据 |
| `app/engine/core/state.py` | N/A | 核心领域模型 | `WorldState`, `Agent`, `Room`, `TileCoord` | 高 | 新增字段 |
| `app/engine/memory/agent_memory.py` | N/A | Agent 记忆系统 | `AgentMemory.record_*()` | 中 | 记忆策略 |
| `app/engine/agents/profile.py` | N/A | AgentProfile 定义 | `AgentProfile` | 低 | 新增属性 |
| `app/scenarios/base.py` | N/A | ScenarioManifest 基类 | `ScenarioManifest` | 低 | 新增 manifest 字段 |
| `app/scenarios/registry.py` | N/A | 场景注册表 | `list_scenarios()`, `get_scenario()` | 低 | 注册新场景 |
| `config/mcp_config.json` | N/A | MCP 服务器配置 | (JSON 文件) | 中 | 添加/修改 MCP server |
| `easyagent.yaml` | N/A | EasyAgent 模型配置 | (YAML 文件) | 中 | 模型/API 配置 |

### 3.2 MCP Lab 场景

| 文件路径 | 负责人 | 主要功能 | 关键入口函数/类 | 风险 | 常见改动 |
|----------|--------|----------|-----------------|------|----------|
| `app/scenarios/mcp_lab/scenario.py` | N/A | mcp_lab 场景定义 | `_world_factory`, `_runner_factory` | 中 | 新增 agent/修改初始状态 |
| `app/scenarios/mcp_lab/entity.py` | N/A | MCP Lab agent 实体 | `MCPLabEntity.act()`, `_try_mcp_tool()`, `_ensure_mcp_ready()` | 高 | MCP 工具执行逻辑 |
| `app/scenarios/mcp_lab/tools.py` | N/A | MCP 配置加载+注册 | `load_mcp_config()`, `populate_mcp_tools()`, `parse_mcp_result()` | 中 | MCP 服务器配置 |
| `app/scenarios/mcp_lab/factory.py` | N/A | 场景工厂 | `build_runner()` | 中 | entity 实例化 |
| `app/scenarios/mcp_lab/prompts.py` | N/A | System prompt | `SYSTEM_PROMPT`, `TOOL_STYLE_RULES` | 低 | Prompt 调整 |

### 3.3 Wander Chat 场景

| 文件路径 | 负责人 | 主要功能 | 关键入口函数/类 | 风险 | 常见改动 |
|----------|--------|----------|-----------------|------|----------|
| `app/scenarios/wander_chat/scenario.py` | N/A | wander_chat 场景定义 | `_world_factory` (创建 facility rooms) | 中 | 设施/agent 配置 |
| `app/scenarios/wander_chat/entity.py` | N/A | 自主漫游 agent | `AutonomousWanderEntity.act()`, `_llm_decide()`, `_try_facility_tool()` | 高 | 设施工具逻辑 |
| `app/scenarios/wander_chat/planner.py` | N/A | 意图规划+导航 | `WanderPlanner.apply_intention()`, `set_facility_intent()`, `validate_intent()` | 高 | 新增 intent 类型 |
| `app/scenarios/wander_chat/state.py` | N/A | Agent 状态模型 | `AgentIntent`, `WanderAgentState` | 中 | 新增状态字段 |
| `app/scenarios/wander_chat/facility_tool_registry.py` | N/A | 设施-工具注册表 | `Facility`, `FacilityTool`, `FACILITIES`, `find_facility_for_tool()` | 中 | 新增设施/工具 |
| `app/scenarios/wander_chat/tools.py` | N/A | LLM 工具 schema | `build_tool_schemas()` (含 facility tool schemas) | 低 | 新增工具 |
| `app/scenarios/wander_chat/prompts.py` | N/A | System/user prompts | `SYSTEM_PROMPT`, `build_user_prompt()` | 低 | Prompt 调整 |
| `app/scenarios/wander_chat/factory.py` | N/A | 场景工厂 | `build_runner()` (创建 EventBus + entities) | 中 | 依赖注入 |
| `app/world/wander_chat/observation.py` | N/A | 场景感知切片 | `WanderSlice`, `wander_observe_hook()` | 低 | 感知字段 |
| `app/world/wander_chat/environment.py` | N/A | 初始世界定义 | `initial_world()` | 中 | agent spawn 位置 |

### 3.4 前端（Frontend）

| 文件路径 | 负责人 | 主要功能 | 关键入口函数/类 | 风险 | 常见改动 |
|----------|--------|----------|-----------------|------|----------|
| `src/scenes/LabScene.ts` | N/A | 主场景渲染 | `LabScene.rebuildAll()`, `formatRoomLabel()` | 高 | 房间/agent 渲染 |
| `src/render/TmxBackground.ts` | N/A | Scitown TMX 地图 | `TmxBackground.render()` (设施不同颜色) | 中 | 地图层/标记样式 |
| `src/render/AgentSprite.ts` | N/A | Agent 精灵 | `AgentSprite` | 中 | 动画/交互 |
| `src/render/MapBackgroundRenderer.ts` | N/A | 地图渲染器接口 | `MapBackgroundRenderer` | 低 | 接口扩展 |
| `src/render/ProgrammaticGridBackground.ts` | N/A | 程序化网格地图 | `ProgrammaticGridBackground` | 低 | 网格样式 |
| `src/shared/format.ts` | N/A | 日志类型中文标签 | `shortType()`, `logCssClass()` | 低 | 新增标签映射 |
| `src/shared/sprites.ts` | N/A | Sprite key 映射 | `spriteKeyForAgent()` | 低 | 新增精灵 |
| `src/domain/types.ts` | N/A | 前端类型定义 | `Room`, `Agent`, `LogEntry`, `WorldState` | 中 | 新增字段 |
| `src/domain/frames.ts` | N/A | 帧数据类型 | `WorldFrame` | 低 | 新增 patch 类型 |
| `src/store/WorldStore.ts` | N/A | 世界状态 store | `WorldStore` | 中 | 状态管理 |
| `src/config/world.ts` | N/A | 前端世界配置 | `DEFAULT_TICK_INTERVAL_MS` | 低 | 常量调整 |

### 3.5 MCP 服务

| 文件路径 | 负责人 | 主要功能 | 关键入口函数/类 | 风险 | 常见改动 |
|----------|--------|----------|-----------------|------|----------|
| `Seu_Literatrue/server.py` | N/A | 文献检索 MCP (port 7860) | FastMCP server | 低 | 新增工具 |
| `perovskite-mcp-pipeline/run_http.py` | N/A | 钙钛矿计算 MCP 入口 (port 7861) | `create_mcp_server()` | 低 | 端口/传输配置 |
| `perovskite-mcp-pipeline/src/perovskite_mcp/server.py` | N/A | MCP server 创建 | `create_mcp_server()` | 中 | 新增端点 |
| `perovskite-mcp-pipeline/src/perovskite_mcp/config.py` | N/A | 工具配置加载 | `Config.load_tools_into_registry()` | 中 | 工具定义 |

### 3.6 脚本与文档

| 文件路径 | 负责人 | 主要功能 | 关键入口函数/类 | 风险 | 常见改动 |
|----------|--------|----------|-----------------|------|----------|
| `scripts/check_mcp_lab_e2e.sh` | N/A | E2E 一键检查 | bash script | 低 | 新增检查步骤 |
| `docs/mcp_lab_runbook.md` | N/A | MCP Lab 启动手册 | (文档) | 低 | 更新步骤 |
| `docs/MCP-AgentLab-HANDOFF.md` | N/A | 本文档 | (文档) | — | 更新记录 |

### 3.7 EasyAgent 框架（兼容修复）

| 文件路径 | 负责人 | 主要功能 | 关键入口函数/类 | 风险 | 常见改动 |
|----------|--------|----------|-----------------|------|----------|
| `EasyAgent-main/easyagent/model/litellm_model.py` | N/A | LLM 调用封装 | `LiteLLMModel.call_with_history()`, `_do_call()` | 高 | 模型兼容修复 |
| `EasyAgent-main/easyagent/config/base.py` | N/A | 模型配置加载 | `ModelConfig.load()`, `is_debug()` | 中 | 配置路径 |

---

## 4. 本次新增与改动清单

### 4.1 新增文件

| 文件 | 说明 | 若移除的后果 |
|------|------|-------------|
| `app/scenarios/wander_chat/facility_tool_registry.py` | 设施-工具绑定注册表（Facility/FacilityTool/FACILITIES） | wander_chat 无设施概念，工具调用无位置约束 |
| `docs/mcp_lab_runbook.md` | MCP Lab 三服务启动+验收手册 | 新同事无据可依 |
| `scripts/check_mcp_lab_e2e.sh` | 一键 E2E 健康检查脚本 | 回归验收需手动逐条执行 |
| `docs/MCP-AgentLab-HANDOFF.md` | 本文档 | 无系统性交接文档 |
| `EasyAgent-main/easyagent/config/config.yaml` | 模型配置兜底文件（防止 is_debug() 崩溃） | 无此文件时 is_debug() 触发 FileNotFoundError |

### 4.2 修改文件

| 文件 | 改动内容 | 若回退的后果 |
|------|----------|-------------|
| `EasyAgent-main/easyagent/model/litellm_model.py` | `completion_cost()` 加 try/except + warning 日志 | litellm 对未映射模型崩溃，所有 LLM 调用失败 |
| `app/scenarios/mcp_lab/scenario.py` | `_world_factory` 添加 assistant agent 到 world agents | TickLoop 不处理 assistant，无 tool 事件 |
| `app/scenarios/wander_chat/entity.py` | +`_try_facility_tool()`, +`_execute_facility_tool_mock()`, +EventBus | 设施工具无法执行 |
| `app/scenarios/wander_chat/planner.py` | +`set_facility_intent()`, +`go_to_facility` 处理 | 超距工具调用无自动导航 |
| `app/scenarios/wander_chat/tools.py` | facility tool schemas 追加到 LLM 工具列表 | LLM 不知道有设施工具可用 |
| `app/scenarios/wander_chat/prompts.py` | 系统提示增加设施说明，用户提示鼓励工具使用 | LLM 不会主动调用设施工具 |
| `app/scenarios/wander_chat/scenario.py` | `_world_factory` 创建 facility Room 对象 | 前端无设施标记，世界状态无设施 |
| `app/scenarios/wander_chat/factory.py` | EventBus 创建+传递给 entities | 无 tool 事件日志 |
| `frontend/src/shared/format.ts` | +`tool_called`/`tool_result`/`tool_rejected` 中文标签 | 日志显示原始英文 type |
| `frontend/src/render/TmxBackground.ts` | 设施房间用橙色渲染 | facility 和普通 room 视觉无区分 |
| `frontend/src/scenes/LabScene.ts` | `formatRoomLabel()` 显示 facility tool 列表 | 设施标签无工具信息 |

---

## 5. 功能区域说明

### A. MCP 注册与配置区

**入口文件**：`config/mcp_config.json`
**加载代码**：`app/scenarios/mcp_lab/tools.py:25` `load_mcp_config()`

```
输入: mcp_config.json → {"mcpServers": {"literature": {...}, "perovskite": {...}}}
输出: ToolManager 中注册的 MCP 工具函数 (lazy init)
```

**改动边界**（新增 MCP server 时只改这些文件）：
- `config/mcp_config.json` — 添加 server 条目
- `app/scenarios/mcp_lab/tools.py:92` `server_names` 列表 — 添加 server name
- （可选）`scripts/check_mcp_lab_e2e.sh` — 添加新 server 的端口检查

**最小验证**：
```bash
# 检查新 MCP server 可连通
curl -s -X POST http://localhost:<PORT>/mcp \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

### B. Agent 工具执行区（含 lazy init）

**入口文件**：`app/scenarios/mcp_lab/entity.py`
**关键函数**：
- `MCPLabEntity.act()` (line 80) — 主入口
- `MCPLabEntity._ensure_mcp_ready()` (line 57) — lazy init，防重复注册
- `MCPLabEntity._try_mcp_tool()` (line 136) — 执行+事件+错误处理

**lazy init 机制**：
- 首次 act() 时自动触发，后续调用 skip
- 使用 `asyncio.Lock` 防并发竞争
- 无论成功失败都设置 `_mcp_ready = True`，防止重试风暴

**Minimal verification**：
```bash
bash scripts/check_mcp_lab_e2e.sh
```

### C. 设施约束区（Facility-Tool Binding + Proximity Check）

**入口文件**：`app/scenarios/wander_chat/facility_tool_registry.py`
**关键类**：
- `Facility` (line 27) — 设施定义（id, tile, proximity_radius, tools）
- `FacilityTool` (line 18) — 工具定义（tool_name, description, parameters）
- `find_facility_for_tool()` (line 115) — 按工具名查设施
- `Facility.is_agent_in_range()` (line 34) — Manhattan 距离检查

**Proximity check 逻辑**（entity.py:263）：
```python
if not facility.is_agent_in_range(agent_tile):
    # REJECTED: 发布 ToolResultEvent([REJECTED])
    # 调用 planner.set_facility_intent() 开始寻路
    # 返回 Speak("我需要先去「XXX」才能使用...")
else:
    # IN RANGE: 发布 ToolCalledEvent → mock执行 → ToolResultEvent
```

**改动边界**（新增一个 facility 只改这些文件）：
- `app/scenarios/wander_chat/facility_tool_registry.py` — 在 `FACILITIES` 列表添加 Facility
- `app/scenarios/wander_chat/entity.py:324` — 在 `_execute_facility_tool_mock()` 添加 mock 实现
- `app/scenarios/wander_chat/tools.py` — facility tool schemas 自动从 registry 生成，无需手动修改
- `app/scenarios/wander_chat/scenario.py:80-98` — Room 自动从 FACILITIES 创建，无需手动修改
- (可选) `app/scenarios/wander_chat/prompts.py` — 在 SYSTEM_PROMPT 中添加新设施说明

**最小验证**：
```bash
# 创建 wander_chat run，等待 agent 靠近 facility 后检查 tool_called/tool_result
curl -s -X POST http://localhost:8000/api/runs -H "Content-Type: application/json" \
  -d '{"scenarioId":"wander_chat"}'
# 等待 60s 后
curl -s "http://localhost:8000/api/frames?runId=<RUN_ID>&from_frame=0&to_frame=500" \
  | python3 -c "import json,sys; ... 检查 tool_called/tool_result > 0"
```

### D. 导航意图区（go_to_facility）

**入口文件**：`app/scenarios/wander_chat/planner.py`
**关键方法**：
- `set_facility_intent()` (line 205) — 创建 go_to_facility AgentIntent，调用 astar 寻路
- `apply_intention()` (line 150) — `go_to_facility` 分支处理
- `validate_intent()` (line 77) — path 耗尽时转为 at_facility 状态
- `_set_path_intent()` (line 219) — 通用的路径意图设置

**状态机**：
```
go_to_facility (有 path) → 每 tick pop_path_step() → 
  ├─ path 未耗尽: 继续移动 (needs_llm_decision → False, execute_intent → MoveToRoom)
  └─ path 耗尽: validate_intent → at_facility → LLM 可以调用工具
```

**注意**（MVP 限制）：
- `needs_llm_decision()` 在检测到 speech 时返回 True（line 110），可能导致 agent 中途改道
- 长距离导航（>50 步）容易被中断，见 [后续迭代](#9-后续迭代路线图)

**改动边界**（新增 intent 类型）：
- `app/scenarios/wander_chat/state.py` — AgentIntent.type 注释
- `app/scenarios/wander_chat/planner.py` — `apply_intention()`, `validate_intent()`
- `app/scenarios/wander_chat/tools.py` — SetIntentionTool 的 intention enum

**最小验证**：检查 wander_chat 日志中是否出现 `go_to_facility` intent + `agent.move_to` 沿路径移动。

### E. 前端可视化区（设施标注、日志标签）

**入口文件**：
- `frontend/src/render/TmxBackground.ts:50-65` — 设施房间渲染（橙色 vs 蓝色）
- `frontend/src/scenes/LabScene.ts:362-375` — `formatRoomLabel()` 设施工具显示
- `frontend/src/shared/format.ts:9-14` — `shortType()` 日志中文标签

**渲染规则**：
```
room.type === "facility"
  ├─ fill: 0xf0a030 透明度 0.1 (暖橙)
  ├─ stroke: 2px 0xf0a030 透明度 0.6
  └─ label: room.name + tools 列表
room.type !== "facility"
  ├─ fill: 0x4ea7ff 透明度 0.06 (蓝色)
  └─ stroke: 1px 0x4ea7ff 透明度 0.35
```

**改动边界**：
- 设施样式：`TmxBackground.ts:50-65`
- 设施标签：`LabScene.ts:362-375`
- 日志标签：`format.ts:9-14`

**最小验证**：启动前端 dev server，打开 wander_chat，检查地图是否有橙色标记的"图书馆/文献检索"和"计算工作站"。

### F. 验收脚本区

**入口文件**：`scripts/check_mcp_lab_e2e.sh`
**检查步骤**：
1. Env check（DEEPSEEK_API_KEY, EA_DEFAULT_CONFIG, MCP_LITERATURE_TOKEN）
2. Service liveness（7860 GET /, 7861 POST /mcp, 8000 GET /api/health）
3. Tool count（perovskite tools > 2）
4. E2E run + verify tool_called/tool_result > 0

**退出码**：0 = 全部通过，非 0 = 失败。

---

## 6. 单步增量开发指南（Task Cards）

以下 10 个任务卡按难度递增排列，每个可独立执行和验收。

---

### Task 1：给 wander_chat 新增一个 facility 绑定工具

**难度**：★☆☆☆☆ | **预估时间**：30 分钟

**修改文件**：
- `app/scenarios/wander_chat/facility_tool_registry.py`（必改）
- `app/scenarios/wander_chat/entity.py`（必改）
- `app/scenarios/wander_chat/prompts.py`（建议改）

**实施步骤**：
1. 在 `FACILITIES` 中找到目标 facility，或新增一个 Facility
2. 在 facility.tools 列表中添加 `FacilityTool(tool_name="...", description="...", parameters={...})`
3. 在 `_execute_facility_tool_mock()` 的 if/elif 链中添加新的工具分支，返回 JSON
4. （建议）在 `SYSTEM_PROMPT` 中提一句新工具的用途
5. 重启 backend，创建 wander_chat run，等待 agent 调用

**验收命令**：
```bash
# 创建 run
curl -s -X POST http://localhost:8000/api/runs \
  -H "Content-Type: application/json" \
  -d '{"scenarioId":"wander_chat"}'
# 等待 60s 后检查 frames 中的 tool_called/tool_result
```

**回滚方法**：删除新增的 tool 条目和 mock 分支即可。

---

### Task 2：给 MCP Lab 接入新的外部 MCP 服务器

**难度**：★★☆☆☆ | **预估时间**：1 小时

**修改文件**：
- `config/mcp_config.json`（加 server 条目）
- `app/scenarios/mcp_lab/tools.py`（加 server_name 到列表）

**实施步骤**：
1. 在 `config/mcp_config.json` 的 `mcpServers` 中添加新条目：
   ```json
   "new_server": {
     "url": "http://localhost:7862/mcp",
     "transport": "streamable-http",
     "timeout": 60000
   }
   ```
2. 在 `tools.py:92` 的 `server_names` 列表中添加 `"new_server"`
3. 启动新 MCP 服务器
4. 重启 backend，创建 mcp_lab run，验证新工具被调用

**验收命令**：
```bash
# 验证工具注册成功（查看 backend 日志）
grep "MCP 'new_server'" backend.log
# 验证工具被 LLM 调用
curl -s "http://localhost:8000/api/events?runId=<RUN_ID>" | python3 -c "..."
```

**回滚方法**：从 `mcp_config.json` 和 `server_names` 列表中移除即可。

---

### Task 3：修改 wander_chat 设施 proximity_radius

**难度**：★☆☆☆☆ | **预估时间**：10 分钟

**修改文件**：
- `app/scenarios/wander_chat/facility_tool_registry.py`（仅改一个数字）

**实施步骤**：
1. 修改对应 Facility 的 `proximity_radius` 参数（默认 3，Manhattan 距离）
2. 重启 backend，观察 agent 在更远/更近的距离是否能调用工具

**验收命令**：
```bash
python3 -c "
from app.scenarios.wander_chat.facility_tool_registry import FACILITIES
for f in FACILITIES:
    print(f'{f.facility_id}: radius={f.proximity_radius}')
"
```

**回滚方法**：改回原值。

---

### Task 4：添加 wander_chat agent 或在现有 agent 上改配置

**难度**：★★☆☆☆ | **预估时间**：30 分钟

**修改文件**：
- `app/scenarios/wander_chat/scenario.py`（AGENT_PROFILES）
- `app/scenarios/wander_chat/factory.py`（AGENT_IDS）
- `app/world/wander_chat/environment.py`（initial_world 的 agent spawn）

**实施步骤**：
1. 在 `scenario.py` 的 `AGENT_PROFILES` 中添加新 agent profile
2. 在 `factory.py` 的 `AGENT_IDS` 中添加新 agent id
3. 在 `environment.py` 的 `initial_world()` 中添加 agent 初始位置
4. 重启 backend 测试

**验收命令**：
```bash
curl -s "http://localhost:8000/api/snapshot?runId=<RUN_ID>&mode=initial" \
  | python3 -c "import json,sys; print(list(json.load(sys.stdin)['world']['agents'].keys()))"
```

**回滚方法**：从三个文件中移除对应条目。

---

### Task 5：给 wander_chat agent 添加新 personality trait

**难度**：★☆☆☆☆ | **预估时间**：15 分钟

**修改文件**：
- `app/scenarios/wander_chat/scenario.py`（AGENT_PROFILES）
- `app/engine/agents/profile.py`（如需新增 trait 字段）

**实施步骤**：
1. 修改目标 agent 的 `personality`, `goal`, `interests` 字段
2. 或调整 `sociability`, `curiosity`, `talkativeness` 数值
3. 重启 backend，观察 agent 行为变化

**验收命令**：创建 run，观察 agent 的 conversation 行为是否符合预期。
**回滚方法**：改回原值。

---

### Task 6：修改 wander_chat 地图（agent spawn / walkable tiles）

**难度**：★★★☆☆ | **预估时间**：1 小时

**修改文件**：
- `app/world/wander_chat/environment.py`（initial_world 的 agent/tile 配置）
- `app/scenarios/wander_chat/facility_tool_registry.py`（如设施 tile 也需调整）

**实施步骤**：
1. 修改 `initial_world()` 中 agent 的初始 tile 坐标
2. 如需修改可行走区域，检查 `app/engine/space/walkable.py` 的数据源
3. 调整设施坐标与新的 spawn 位置对齐

**验收命令**：
```bash
# 检查初始 snapshot 中 agent 位置和 facility 位置
curl -s "http://localhost:8000/api/snapshot?runId=<RUN_ID>&mode=initial" | python3 -m json.tool | head -60
```

**回滚方法**：git checkout 对应文件。

---

### Task 7：修改前端地图设施标记样式

**难度**：★★☆☆☆ | **预估时间**：30 分钟

**修改文件**：
- `frontend/src/render/TmxBackground.ts`

**实施步骤**：
1. 修改 facility 的 `fillStyle` / `lineStyle` 参数（颜色、透明度、线宽）
2. 或为非 facility room 添加不同的渲染逻辑
3. `npm run dev` 查看效果

**验收命令**：打开前端 wander_chat 场景，目视检查设施标记样式。
**回滚方法**：改回原色值。

---

### Task 8：添加新的前端日志类型标签

**难度**：★☆☆☆☆ | **预估时间**：10 分钟

**修改文件**：
- `frontend/src/shared/format.ts`

**实施步骤**：
1. 在 `shortType()` 中添加新的 if 分支：
   ```typescript
   if (type === "agent.xxx") return "中文标签";
   ```
2. 可选在 `logCssClass()` 中添加 CSS class 映射

**验收命令**：前端日志面板查看新类型的显示。
**回滚方法**：删除新增分支。

---

### Task 9：修复 litellm 模型兼容性问题

**难度**：★★☆☆☆ | **预估时间**：30 分钟

**修改文件**：
- `EasyAgent-main/easyagent/model/litellm_model.py`

**常见场景**：
- 新增模型但 litellm 无对应 cost 映射 → 确保 `completion_cost()` 有 try/except
- 模型名格式不匹配 → 检查 `ModelConfig.load() → get_model()` 的 `api_type/name` 拼接
- 配置文件找不到 → 检查 `is_debug()` 调用链和 `EA_DEFAULT_CONFIG` 是否设置

**验收命令**：
```bash
grep "LLM call failed\|completion_cost failed" backend.log
# 应该 0 条记录
```

**回滚方法**：git checkout 该文件。

---

### Task 10：添加新的验收脚本检查项

**难度**：★★☆☆☆ | **预估时间**：20 分钟

**修改文件**：
- `scripts/check_mcp_lab_e2e.sh`

**实施步骤**：
1. 在脚本中添加新的检查函数（参考现有 check 模式）
2. 按照 "echo section header → curl/check → pass/fail" 的格式
3. 确保退出码正确

**验收命令**：
```bash
bash scripts/check_mcp_lab_e2e.sh
echo $?  # 0 = 全部通过
```

**回滚方法**：删除新增的检查步骤。

---

### Task 11：对接真实 MCP 工具（替换 mock 实现）

**难度**：★★★☆☆ | **预估时间**：2 小时

**修改文件**：
- `app/scenarios/wander_chat/entity.py`（修改 `_try_facility_tool` 为真实 MCP 调用）
- 可能需要 `app/scenarios/wander_chat/tools.py`

**实施步骤**：
1. 在 `_try_facility_tool` 的 in-range 分支中，参考 mcp_lab 的 `_try_mcp_tool` 逻辑
2. 注册 facility MCP 工具到 ToolManager
3. 调用 `tool.execute(**args)` 代替 `_execute_facility_tool_mock`
4. 保留 proximity check 逻辑不变
5. E2E 测试真实工具返回结果

**验收命令**：
```bash
# 工具结果不再是 mock JSON 格式
curl -s "http://localhost:8000/api/frames?runId=<RUN_ID>&from_frame=0&to_frame=500" \
  | python3 -c "import json,sys; ... 检查 tool_result 内容非 mock"
```

**回滚方法**：将 MCP 调用改回 `_execute_facility_tool_mock`。

---

### Task 12：让 wander_chat agent 在到达 facility 后自动调用工具

**难度**：★★★☆☆ | **预估时间**：2 小时

**修改文件**：
- `app/scenarios/wander_chat/planner.py`
- `app/scenarios/wander_chat/entity.py`
- `app/scenarios/wander_chat/prompts.py`

**当前限制**（MVP）：agent 到达 facility 后 state 变为 `at_facility`，但需要 LLM 再次决策才会调用工具。

**改进方向**：
1. 在 `validate_intent()` 中将 `at_facility` 与原始工具调用意图关联
2. 在 `needs_llm_decision()` 中检测 `at_facility` 时强制触发 LLM
3. 在 prompt 中提示"你已到达设施，可以调用工具了"

**验收命令**：观察日志中 agent 到达 facility 后 1-2 tick 内是否有 tool_called。
**回滚方法**：恢复到当前 `at_facility` 状态等待 LLM 自然决策。

---

## 7. 高频故障与排查手册

### 7.1 模块导入失败

**症状**：
```
ModuleNotFoundError: No module named 'perovskite_mcp'
```

**根因**：PYTHONPATH 不包含 MCP 项目源码目录。

**解决**：
```bash
cd perovskite-mcp-pipeline
PYTHONPATH=src python run_http.py
```

### 7.2 端口冲突

**症状**：
```
OSError: [Errno 48] Address already in use
```

**根因**：之前的进程未正常退出。

**解决**：
```bash
# 查看占用
lsof -i :7860 -i :7861 -i :8000 | grep LISTEN
# 杀死占用
kill $(lsof -ti :8000)
```

### 7.3 环境变量缺失

**症状 1**：`LLM call failed` 刷屏（OpenAIError: Missing credentials）

**根因**：`OPENAI_API_KEY` 或 `DEEPSEEK_API_KEY` 未设置。

**解决**：
```bash
source ~/.zshrc 2>/dev/null
export OPENAI_API_KEY="$DEEPSEEK_API_KEY"
```

**症状 2**：`FileNotFoundError: .../easyagent/config/config.yaml`

**根因**：`is_debug()` 调用链触发了 `AppConfig.load()` 但 `config.yaml` 不存在。

**解决**：
```bash
export EA_DEFAULT_CONFIG="/path/to/backend/easyagent.yaml"
# 或创建最小 config.yaml 到 EasyAgent-main/easyagent/config/
```

**症状 3**：MCP 连接失败，返回 401/403

**根因**：`MCP_LITERATURE_TOKEN` 未设置或与 server 端不匹配。

**解决**：
```bash
export MCP_LITERATURE_TOKEN="lit-demo-token"
```

### 7.4 代理导致 localhost 502

**症状**：
```
httpx.ConnectError: [Errno 61] Connection refused
# 或
curl localhost:7860 → 502 Bad Gateway
```

**根因**：系统代理（如 Clash、V2Ray）拦截了 localhost 请求。

**解决**：
```bash
export NO_PROXY="localhost,127.0.0.1,.local,.internal,0.0.0.0,::1"
export no_proxy="localhost,127.0.0.1,.local,.internal,0.0.0.0,::1"
# 192.168.x.x 段也建议加
```

### 7.5 LLM 模型/配置不匹配

**症状**：Agent 一直返回 `Wait()`，日志中无 message 事件。

**根因之一**：`LITELLM_MODEL` 指向的模型不在 `easyagent.yaml` 的 models 列表中。

**根因之二**：litellm 使用了错误的 provider（如把 deepseek 当 openai 调用）。

**解决**：
```bash
# 确保 LITELLM_MODEL 和 easyagent.yaml 中 model key 一致
export LITELLM_MODEL=deepseek-chat
# 检查 easyagent.yaml:
# models:
#   deepseek-chat:
#     api_type: deepseek
#     base_url: https://api.deepseek.com/v1
```

### 7.6 tool_called / tool_result 不出现 — 定位顺序

**步骤 1**：检查 LLM 是否正常调用。
```bash
grep "LLM call failed" backend.log
# 如果 > 0，先解决 7.3 / 7.5
```

**步骤 2**（MCP Lab）：检查 MCP 工具是否注册成功。
```bash
grep "MCP '" backend.log
# 预期: MCP 'literature': N tools registered [...]
# 如果未出现，检查 7.4（代理拦截）
```

**步骤 3**（Wander Chat）：检查 facility room 是否在 world state 中。
```bash
curl -s "http://localhost:8000/api/snapshot?runId=<RID>&mode=initial" \
  | python3 -c "import json,sys; r=json.load(sys.stdin)['world']['rooms']; print(len(r))"
# 预期 >= 2 (library, compute_lab)
```

**步骤 4**：检查 EventBus 是否传递给 entity。
```bash
grep "EventBus" app/scenarios/wander_chat/factory.py
# 应该看到 EventBus 创建并传递
```

**步骤 5**：检查 bridge 是否安装。
```bash
grep "bridge.install" app/engine/runs/manager.py
# 应该看到 easyagent_bridge.install(runtime.bus, sink)
```

---

## 8. 验收与回归基线

### 8.1 一键脚本

```bash
cd ./agenticMlab/Agentic-Lab-main/backend
source ~/.zshrc 2>/dev/null
bash scripts/check_mcp_lab_e2e.sh
```

### 8.2 手工最小验收（3 步）

**Step 1**：三服务 liveness
```bash
curl -s http://localhost:7860/                    # → {"status":"ok",...}
curl -s -X POST http://localhost:7861/mcp ...      # → tools list
curl -s http://localhost:8000/api/health            # → {"ok":true,...}
```

**Step 2**：MCP Lab E2E
```bash
RID=$(curl -s -X POST http://localhost:8000/api/runs \
  -H "Content-Type: application/json" \
  -d '{"scenarioId":"mcp_lab","initialTask":"调用 health_check 然后 list_available_tools"}' \
  | python3 -c "import json,sys; print(json.load(sys.stdin)['runId'])")
sleep 30
curl -s "http://localhost:8000/api/events?runId=$RID" | python3 -c "
import json,sys
events = json.load(sys.stdin).get('events',[])
tc = sum(1 for e in events if e.get('intent')=='tool_called')
tr = sum(1 for e in events if e.get('intent')=='tool_result')
assert tc>0 and tr>0, f'FAIL: tc={tc} tr={tr}'
print(f'PASS: tool_called={tc} tool_result={tr}')
"
```

**Step 3**：Wander Chat 设施工具 E2E
```bash
RID=$(curl -s -X POST http://localhost:8000/api/runs \
  -H "Content-Type: application/json" \
  -d '{"scenarioId":"wander_chat"}' \
  | python3 -c "import json,sys; print(json.load(sys.stdin)['runId'])")
# 等待 run 完成 (150 ticks)
sleep 90
curl -s "http://localhost:8000/api/frames?runId=$RID&from_frame=0&to_frame=500" | python3 -c "
import json,sys
data = json.load(sys.stdin)
frames = data.get('frames',[])
tc = sum(1 for f in frames for l in f.get('logs',[]) if l['type']=='agent.tool_called')
tr = sum(1 for f in frames for l in f.get('logs',[]) if l['type']=='agent.tool_result')
print(f'tool_called={tc} tool_result={tr}')
assert tc>0, 'FAIL: no tool_called'
assert tr>0, 'FAIL: no tool_result'
# 检查至少有一个 REJECTED
has_rej = any('REJECTED' in l.get('message','') for f in frames for l in f.get('logs',[]) if l['type']=='agent.tool_result')
print(f'has_rejected={has_rej}')
assert has_rej, 'FAIL: no rejection events'
print('PASS: facility tool flow verified')
"
```

### 8.3 回归检查的量化指标

| 指标 | MCP Lab | Wander Chat | 判定标准 |
|------|---------|-------------|----------|
| `tool_called` 事件数 | ≥ 2 | ≥ 2 | 至少有一次成功调用 |
| `tool_result` 事件数 | ≥ 2 | ≥ 4 | 含成功+拒绝 |
| tool_result 非空 | 100% | 100% | 无空 result |
| `[REJECTED]` 出现 | 不适用 | ≥ 1 | 拒绝逻辑生效 |
| LLM call failed = 0 | 必须 | 必须 | 无 LLM 调用失败 |
| 初始 snapshot rooms | N/A | = 2 | 设施 Room 存在 |
| facility room.type | N/A | = "facility" | 前端区分渲染 |

### 8.4 通过标准

- `check_mcp_lab_e2e.sh` 返回 exit code 0
- 手工验收 Step 2 + Step 3 的 assert 全部通过
- backend 日志中无 `LLM call failed` 或 `completion_cost failed`
- 前端 wander_chat 场景可看到橙色 facility 标记

---

## 9. 后续迭代路线图（两周视角）

### P0（立即做，本周内）

| 任务 | 收益 | 风险 | 前置依赖 |
|------|------|------|----------|
| wander_chat 设施 mock → 真实 MCP 对接 | 工具结果有实际科研价值 | 中（需 MCP 协议兼容） | MCP servers 已在线 |
| 修复 is_debug() 崩溃（补 config.yaml 或优化回退逻辑） | 消除 FileNotFoundError | 低 | 无 |
| 清理 wander_chat factory.py 中 EventBus 双重初始化 | 消除双倍事件 | 低 | 无 |

### P1（下个迭代，1-2 周）

| 任务 | 收益 | 风险 | 前置依赖 |
|------|------|------|----------|
| go_to_facility 导航中断优化（speech 时延迟而非放弃导航） | Agent 能到达远处的 facility | 中（需调整 needs_llm_decision 优先级） | P0 完成 |
| 前端设施房间 hover tooltip 显示工具详情 | 用户体验提升 | 低 | 无 |
| Agent 到达 facility 后自动调用目标工具（减少空转 tick） | 提升工具调用成功率 | 中 | P1 导航优化 |
| MCP Lab 支持多 agent 并行工作 | 拓展场景能力 | 中 | 需 world state 支持 |

### P2（优化项，2-4 周）

| 任务 | 收益 | 风险 | 前置依赖 |
|------|------|------|----------|
| Litellm cost 监控仪表板 | LLM 成本可视化 | 低 | 日志系统 |
| wander_chat prompt 工程化（变量驱动而非硬编码） | prompt 可维护性 | 低 | 无 |
| 前端 Phaser 性能优化（大量 agent/room 时） | 流畅度 | 中 | profiling |
| 端到端 CI check（GitHub Actions 跑 check script） | 自动化验收 | 低 | CI 环境需 pg+redis |

---

## 10. 新同事上手清单

### Day 1：环境搭建 + 跑通

**上午：环境**
```bash
# 1. 确认依赖
python3 --version   # >= 3.12
node --version      # >= 18
# PostgreSQL 5432 / Redis 6379 在线

# 2. 设置环境变量
source ~/.zshrc
export DEEPSEEK_API_KEY="sk-..."          # 找同事要
export EA_DEFAULT_CONFIG="$(pwd)/easyagent.yaml"  # backend 目录下
export LITELLM_MODEL=deepseek-chat
export MCP_LITERATURE_TOKEN="lit-demo-token"
export NO_PROXY="localhost,127.0.0.1"
export no_proxy="localhost,127.0.0.1"

# 3. 安装 Python 依赖
cd Agentic-Lab-main/backend
pip install -r requirements.txt

# 4. 安装前端依赖
cd ../frontend
npm install
```

**下午：启动 + 跑通**
```bash
# 1. 启动三服务（参考 docs/mcp_lab_runbook.md）
# 终端 1: Seu_Literatrue MCP (port 7860)
# 终端 2: Perovskite MCP (port 7861)
# 终端 3: Agentic-Lab Backend (port 8000)

# 2. 跑验收脚本
cd Agentic-Lab-main/backend
bash scripts/check_mcp_lab_e2e.sh

# 3. 启动前端看效果
cd Agentic-Lab-main/frontend
npm run dev
# 打开 http://localhost:5173，创建 wander_chat run 看地图+agent+设施
```

**必读文件**（当晚）：
1. 本文档（MCP-AgentLab-HANDOFF.md）
2. `docs/mcp_lab_runbook.md`
3. `app/scenarios/mcp_lab/entity.py`（理解 MCP 调用链路）

### Day 2：完成一个小改动并提 PR

**推荐第一个任务**：Task 3（修改 proximity_radius）

**流程**：
1. 修改 `facility_tool_registry.py` 中一个 Facility 的 `proximity_radius`
2. 重启 backend
3. 创建 wander_chat run，观察 agent 在更远距离能否调用工具
4. 确认变更符合预期后，改回原值或提交

**提交流程**：
```bash
git checkout -b feat/adjust-proximity-radius
# ... 修改代码
git add app/scenarios/wander_chat/facility_tool_registry.py
git commit -m "feat: adjust facility proximity radius from 3 to 5"
# 注意：本仓库可能未配置 git remote，请确认后再 push
```

---

## 11. 术语表

| 术语 | 全称/解释 | 上下文 |
|------|-----------|--------|
| **MCP** | Model Context Protocol | Anthropic 定义的工具调用协议，本项目中指 MCP server (FastMCP) |
| **FastMCP** | FastMCP (fastmcp Python 包) | 用于构建 MCP server 的 Python 框架 |
| **litellm** | LiteLLM Python 包 | 统一的 LLM API 调用层，支持多 provider |
| **ToolCalledEvent** | `easyagent.events.types.ToolCalledEvent` | 工具被调用时发布的事件 |
| **ToolResultEvent** | `easyagent.events.types.ToolResultEvent` | 工具返回结果时发布的事件 |
| **EventBus** | `easyagent.events.bus.EventBus` | 发布-订阅事件总线，解耦 entity 和日志 |
| **EventSink** | `app.engine.events.sink.EventSink` | 事件暂存和批量提交的立面 |
| **bridge** | `app.engine.runs.bridge` | EasyAgent EventBus → EventSink 的适配层 |
| **TickLoop** | `app.engine.scheduling.tick_loop.TickLoop` | 主循环调度器，每 tick 驱动所有 agent |
| **ProximityGrouper** | `app.engine.scheduling.ProximityGrouper` | 按 tile 距离聚类 agent，用于对话感知 |
| **SimWorld** | `app.engine.world.SimWorld` | 模拟世界，管理 agent/room 状态和 observe/apply |
| **WorldState** | `app.engine.core.state.WorldState` | 世界状态的纯数据模型（agents, rooms, tasks, logs） |
| **AgentIntent** | `app.scenarios.wander_chat.state.AgentIntent` | Wander agent 的当前意图（go_find_agent, explore, go_to_facility, etc.） |
| **WanderPlanner** | `app.scenarios.wander_chat.planner.WanderPlanner` | Intent 规划和 A* 导航的核心类 |
| **Facility** | `app.scenarios.wander_chat.facility_tool_registry.Facility` | 物理设施，绑定工具和位置 |
| **FacilityTool** | `facility_tool_registry.FacilityTool` | 设施上的工具定义 |
| **proximity_radius** | 邻近半径 | 设施的有效范围（Manhattan 距离），默认 3 |
| **Manhattan distance** | 曼哈顿距离 | `|x1-x2| + |y1-y2|`，用于 proximity check |
| **A\*** | A-star 寻路算法 | `app.engine.space.pathfinding.astar()` |
| **lazy init** | 延迟初始化 | MCP 工具在首次 act() 时才注册，而非构造函数中 |
| **completion_cost** | litellm API | litellm 的 token 计费函数，对未映射模型可能崩溃 |
| **TMX** | Tiled Map XML/JSON | Phaser.js 支持的瓦片地图格式 |
| **Scitown** | Scitown 地图 | wander_chat 使用的 2560×1600px 地图（160×100 tiles，tile_size=16） |
| **mock execution** | 模拟执行 | MVP 中 wander_chat 工具返回假 JSON，未对接真实 MCP |

---

## 12. 最小文件阅读顺序

从这 3 个文件开始读，递进理解系统：

### Step 1：理解 MCP 调用链路（20 分钟）

```
app/scenarios/mcp_lab/entity.py
```
这是最简洁的单 agent MCP 调用实现。读完你会理解：
- `_ensure_mcp_ready()` lazy init 模式
- `_try_mcp_tool()` 的 tool_called → execute → tool_result 流程
- EventBus 事件的发布时机

### Step 2：理解设施绑定逻辑（20 分钟）

```
app/scenarios/wander_chat/entity.py
```
对比 mcp_lab/entity.py，重点关注：
- `_try_facility_tool()` 中的 proximity check（line 263）
- 超距拒绝后 `set_facility_intent()` 触发导航（line 287）
- `_execute_facility_tool_mock()` 的 mock 实现（line 324）

### Step 3：理解事件如何到前端（15 分钟）

```
app/engine/runs/bridge.py
```
读完你会理解：
- `_on_tool_called` 和 `_on_tool_result` 如何转换 EventBus 事件为 EventSink 日志
- `log_type` 如何映射到前端 `shortType()` 的中文标签

---

> **本文档由实际代码分析生成，所有路径和函数名可在当前仓库中验证。**
> **如有疑问，联系上一任维护者或在仓库中搜索相关关键字。**
