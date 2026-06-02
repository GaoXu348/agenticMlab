# Agentic Lab

[English](README.md) | [简体中文](README.zh-CN.md)

Agentic Lab 是一个基于 EasyAgent 构建的多智能体仿真平台。项目采用后端优先的设计：多个自主智能体在共享世界中观察环境、调用工具、产生意图，并通过事件驱动的运行时推动仿真向前演化。

这个项目适合用于探索结构化世界中的智能体行为，例如协作、移动、局部交流、记忆、任务执行、回放，以及不同场景下的世界规则。

## 核心能力

- 基于 EasyAgent 的多智能体运行时
- 可插拔的场景注册机制，用于切换不同仿真世界
- 基于 PostgreSQL 的事件溯源后端
- 基于 Redis 的实时世界快照与帧流推送
- 用于 run 生命周期、快照、事件和回放帧的 REST API
- 用于实时观察仿真的 WebSocket 流
- 模块化后端结构，清晰划分 agents、tools、memory、world、scheduling、storage 等能力
- 基于 Vite/Phaser 的前端观察界面

## 架构

后端将 scenario 视为最主要的组装单元。共享的 engine 模块提供通用运行能力，每个 scenario 负责自己的智能体、prompt、工具、世界初始化和领域规则。

```text
backend/app/
  api/                HTTP 与 WebSocket 路由
  engine/             共享仿真引擎模块
    agents/           智能体接口与 profile
    communication/    对话与邻近关系逻辑
    core/             action、state、protocol、perception、projection
    events/           事件暂存、提交、sink、事件模型
    memory/           智能体记忆接口与实现
    runs/             run 生命周期管理与 EasyAgent bridge
    scheduling/       tick loop 调度
    space/            寻路与可行走区域工具
    store/            PostgreSQL、Redis、快照、清理逻辑
    tools/            工具 schema 抽象
  scenarios/          场景组装与场景专属实现
    demo_lab/         协作实验室场景
    wander_chat/      漫游对话场景
  world/              场景世界定义与 projection
    demo_lab/
    wander_chat/
  assets/             地图与静态仿真资源
  config.py           基于环境变量的应用配置
  main.py             FastAPI 入口
```

运行时的数据流大致如下：

```text
ScenarioManifest
  -> RunManager
  -> TickLoop
  -> Agent entities
  -> Tool intents
  -> Event sink / committer
  -> PostgreSQL event log + Redis live snapshot
  -> REST / WebSocket observers
```

## 环境要求

- Docker 与 Docker Compose，推荐用于完整启动
- Python 3.12，用于本地后端开发
- Node.js 20+，用于本地前端开发
- PostgreSQL 16 与 Redis 7，如果不使用 Docker 运行

模型服务的凭证配置在 `backend/easyagent.yaml` 中。运行时与服务配置放在根目录 `.env` 中。

## 快速开始

1. 创建本地配置文件：

```bash
cp .env.example .env
cp backend/easyagent.yaml.example backend/easyagent.yaml
```

2. 编辑 `backend/easyagent.yaml`，填入 EasyAgent 需要使用的模型服务凭证。

3. 启动完整服务：

```bash
docker compose up --build
```

4. 打开服务：

```text
Frontend:     http://localhost:3000
Backend API:  http://localhost:8000
Health:       http://localhost:8000/api/health
```

## 开发模式

使用 Docker 进行带源码挂载的开发：

```bash
docker compose -f docker-compose.dev.yml up --build
```

只启动本地后端时，请先启动 PostgreSQL 和 Redis，然后执行：

```bash
cd backend
pip install -e .
alembic upgrade head
python -m app.main
```

只启动本地前端：

```bash
cd frontend
npm install
npm run dev
```

## 配置

`.env` 中的常用配置：

```env
LITELLM_MODEL=gpt-4o-mini
LAB_TICK_INTERVAL_MS=400
LAB_SNAPSHOT_EVERY_TICKS=50
LAB_MAX_TICKS_PER_RUN=200
LAB_WIPE_ON_BOOT=false
VITE_BACKEND_HTTP=http://localhost:8000
VITE_BACKEND_WS=ws://localhost:8000/ws/observe
```

数据库与 Redis 也可以通过环境变量配置：

```env
PG_DSN=postgresql+asyncpg://lab:lab@localhost:5432/lab
PG_DSN_SYNC=postgresql+psycopg2://lab:lab@localhost:5432/lab
REDIS_URL=redis://localhost:6379/0
```

`LAB_WIPE_ON_BOOT=true` 会在启动时清空 PostgreSQL 与 Redis 状态。这个选项只建议在本地开发时使用。

## API 概览

列出可用场景：

```bash
curl http://localhost:8000/api/registries
```

创建 run：

```bash
curl -X POST http://localhost:8000/api/runs \
  -H 'Content-Type: application/json' \
  -d '{"scenarioId":"wander_chat","label":"Wander Chat"}'
```

列出 runs：

```bash
curl http://localhost:8000/api/runs
```

读取最新世界快照：

```bash
curl 'http://localhost:8000/api/snapshot?runId=<run_id>'
```

暂停、继续和调速：

```bash
curl -X POST http://localhost:8000/api/runs/<run_id>/control/pause
curl -X POST http://localhost:8000/api/runs/<run_id>/control/play
curl -X POST http://localhost:8000/api/runs/<run_id>/control/speed \
  -H 'Content-Type: application/json' \
  -d '{"tick_interval_ms":200}'
```

向 run 中发送任务：

```bash
curl -X POST http://localhost:8000/api/runs/<run_id>/tasks \
  -H 'Content-Type: application/json' \
  -d '{"content":"Start a discussion about the next experiment."}'
```

观察实时帧流：

```text
ws://localhost:8000/ws/observe?runId=<run_id>
```

回放数据可以通过以下接口读取：

```text
GET /api/events?runId=<run_id>
GET /api/frames?runId=<run_id>&from_frame=0&to_frame=100
```

## 场景

场景通过 `backend/app/scenarios/<scenario>/scenario.py` 中的 `ScenarioManifest` 注册。

一个场景通常定义：

- `id` 与展示元信息
- 初始世界工厂
- 智能体 runner 工厂
- 智能体 profile
- action 或 intent handler
- 默认任务与前端展示提示

当前场景：

- `demo_lab`：面向任务执行的协作实验室场景
- `wander_chat`：智能体在类城镇地图中移动并进行局部对话的场景

## 开发检查

编译后端：

```bash
python -m compileall backend/app
```

验证场景发现：

```bash
PYTHONPATH=backend python -c "from app.scenarios.registry import list_scenarios; print(list_scenarios())"
```

前端类型检查：

```bash
cd frontend
npm run typecheck
```

## 项目状态

Agentic Lab 是一个仍在持续演进的研究与原型项目。后端架构刻意保持模块化，以便在不重写运行时的前提下扩展新的场景、世界模型、工具和智能体实现。
