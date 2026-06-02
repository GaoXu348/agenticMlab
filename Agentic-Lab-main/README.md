# Agentic Lab

[English](README.md) | [简体中文](README.zh-CN.md)

Agentic Lab is an experimental multi-agent simulation platform built around EasyAgent. It provides a backend-first environment where autonomous agents can observe a shared world, reason with tools, produce intents, and advance the simulation through an event-sourced runtime.

The project is designed for exploring agent behavior in structured worlds: collaboration, movement, local communication, memory, task execution, replay, and scenario-specific world rules.

## Features

- Multi-agent runtime powered by EasyAgent
- Scenario registry for switching between independent simulation worlds
- Event-sourced backend with PostgreSQL persistence
- Redis-backed live world snapshots and frame streaming
- REST APIs for run lifecycle, snapshots, events, and replay frames
- WebSocket live observation stream
- Modular backend layout for agents, tools, memory, world logic, scheduling, and storage
- Vite/Phaser frontend for observing running simulations

## Architecture

The backend treats a scenario as the main assembly unit. Shared engine modules provide reusable runtime capabilities, while each scenario owns its concrete agents, prompts, tools, world initialization, and domain rules.

```text
backend/app/
  api/                HTTP and WebSocket routes
  engine/             Shared simulation engine modules
    agents/           Agent interfaces and profiles
    communication/    Conversation and proximity logic
    core/             Actions, state, protocols, perception, projection
    events/           Event staging, committing, sinks, event models
    memory/           Agent memory interfaces and implementations
    runs/             Run lifecycle management and EasyAgent bridge
    scheduling/       Tick loop orchestration
    space/            Pathfinding and walkability helpers
    store/            PostgreSQL, Redis, snapshots, cleanup
    tools/            Tool schema abstractions
  scenarios/          Scenario assembly and scenario-specific implementations
    demo_lab/         Collaborative lab scenario
    wander_chat/      Wandering conversation scenario
  world/              Scenario world definitions and projections
    demo_lab/
    wander_chat/
  assets/             Maps and static simulation assets
  config.py           Environment-based application settings
  main.py             FastAPI entrypoint
```

At runtime, the flow is:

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

## Requirements

- Docker and Docker Compose for the recommended setup
- Python 3.12 for local backend development
- Node.js 20+ for local frontend development
- PostgreSQL 16 and Redis 7 if running without Docker

Model provider credentials are configured through `backend/easyagent.yaml`. Runtime and service settings are configured through the root `.env`.

## Quick Start

1. Create local configuration files:

```bash
cp .env.example .env
cp backend/easyagent.yaml.example backend/easyagent.yaml
```

2. Edit `backend/easyagent.yaml` and set the model provider credentials you want EasyAgent to use.

3. Start the full stack:

```bash
docker compose up --build
```

4. Open the services:

```text
Frontend:     http://localhost:3000
Backend API:  http://localhost:8000
Health:       http://localhost:8000/api/health
```

## Development Mode

For a Docker-based development loop with mounted source code:

```bash
docker compose -f docker-compose.dev.yml up --build
```

For backend-only local development, run PostgreSQL and Redis first, then:

```bash
cd backend
pip install -e .
alembic upgrade head
python -m app.main
```

For frontend-only local development:

```bash
cd frontend
npm install
npm run dev
```

## Configuration

Common settings in `.env`:

```env
LITELLM_MODEL=gpt-4o-mini
LAB_TICK_INTERVAL_MS=400
LAB_SNAPSHOT_EVERY_TICKS=50
LAB_MAX_TICKS_PER_RUN=200
LAB_WIPE_ON_BOOT=false
VITE_BACKEND_HTTP=http://localhost:8000
VITE_BACKEND_WS=ws://localhost:8000/ws/observe
```

Database and Redis settings are also available through environment variables:

```env
PG_DSN=postgresql+asyncpg://lab:lab@localhost:5432/lab
PG_DSN_SYNC=postgresql+psycopg2://lab:lab@localhost:5432/lab
REDIS_URL=redis://localhost:6379/0
```

`LAB_WIPE_ON_BOOT=true` clears PostgreSQL and Redis state on startup. Use it only for local development.

## API Overview

List available scenarios:

```bash
curl http://localhost:8000/api/registries
```

Create a run:

```bash
curl -X POST http://localhost:8000/api/runs \
  -H 'Content-Type: application/json' \
  -d '{"scenarioId":"wander_chat","label":"Wander Chat"}'
```

List runs:

```bash
curl http://localhost:8000/api/runs
```

Read the latest snapshot:

```bash
curl 'http://localhost:8000/api/snapshot?runId=<run_id>'
```

Pause, resume, and change speed:

```bash
curl -X POST http://localhost:8000/api/runs/<run_id>/control/pause
curl -X POST http://localhost:8000/api/runs/<run_id>/control/play
curl -X POST http://localhost:8000/api/runs/<run_id>/control/speed \
  -H 'Content-Type: application/json' \
  -d '{"tick_interval_ms":200}'
```

Send a task into a run:

```bash
curl -X POST http://localhost:8000/api/runs/<run_id>/tasks \
  -H 'Content-Type: application/json' \
  -d '{"content":"Start a discussion about the next experiment."}'
```

Observe live frames:

```text
ws://localhost:8000/ws/observe?runId=<run_id>
```

Replay data is available through:

```text
GET /api/events?runId=<run_id>
GET /api/frames?runId=<run_id>&from_frame=0&to_frame=100
```

## Scenarios

Scenarios are registered through `ScenarioManifest` in `backend/app/scenarios/<scenario>/scenario.py`.

A scenario defines:

- `id` and display metadata
- initial world factory
- agent runner factory
- agent profiles
- action or intent handlers
- default task and frontend display hints

Current scenarios:

- `demo_lab`: a collaborative lab workflow with task-oriented actions
- `wander_chat`: agents moving through a town-like map and holding local conversations

## Development Checks

Compile the backend:

```bash
python -m compileall backend/app
```

Verify scenario discovery:

```bash
PYTHONPATH=backend python -c "from app.scenarios.registry import list_scenarios; print(list_scenarios())"
```

Type-check the frontend:

```bash
cd frontend
npm run typecheck
```

## Project Status

Agentic Lab is an active research and prototyping codebase. The backend architecture is intentionally modular so new scenarios, world models, tools, and agent implementations can be added without rewriting the runtime.
