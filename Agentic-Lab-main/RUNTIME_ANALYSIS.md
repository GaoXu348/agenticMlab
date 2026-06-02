# EasyAgent Runtime 调度机制分析

## 问题根源

从日志可以看到两个 agent 同时去打水的问题：
```
18:27:51 alice 调用工具 inspect_world
18:27:53 alice → *: 我去吧，你在 home 等我。
18:27:55 alice 调用工具 move_to(well)

18:28:05 bob 调用工具 inspect_world  
18:28:07 bob → *: 我去打水。
18:28:10 bob 调用工具 move_to(well)
```

## EasyAgent Runtime 架构分析

### 1. Runtime 类型层次

```
BaseRuntime (抽象基类)
  └─ TickBasedRuntime (tick 循环 + 策略)
       ├─ ParallelRuntime (并行调度)
       ├─ SequentialRuntime (顺序调度)
       └─ ShuffledRuntime (随机顺序调度) ← 当前使用
```

### 2. 当前配置

在 `role_agents.py:104-115` 中：
```python
runtime = LabTickRuntime(
    agents={"alice": alice, "bob": bob},
    step_policy=DeliverToRecipients(),  # 消息路由策略
    stop_policy=AnyOf([...]),           # 停止条件
    dispatcher=dispatcher,
    tick_interval_ms=settings().lab_tick_interval_ms,
    name="lab",
)
```

`LabTickRuntime` 继承自 `ShuffledRuntime`，意味着：
- **每个 tick 内，agent 执行顺序是随机的**
- **但是是顺序执行，不是并行**

### 3. 关键调度逻辑

#### 3.1 Shuffled 调度策略 (policies.py:142-154)

```python
class Shuffled:
    def order(self, session_ids: list[SessionId], state: "RuntimeState") -> list[list[SessionId]]:
        shuffled = list(session_ids)
        random.shuffle(shuffled)  # 每个 tick 随机打乱顺序
        return [[sid] for sid in shuffled]  # 返回单个 agent 的批次列表
```

**关键点**：返回 `[[alice], [bob]]` 或 `[[bob], [alice]]`，每个 agent 单独一个批次。

#### 3.2 批次执行逻辑 (base.py:314-341)

```python
async def _run_batch(self, deliveries: list[Delivery]) -> list[BaseEvent]:
    grouped = self._group_deliveries(deliveries)
    agent_ids = list(grouped.keys())
    batches = self._schedule_policy.order(agent_ids, self._state)  # 获取批次
    
    all_produced: list[BaseEvent] = []
    for batch in batches:  # 遍历每个批次
        batch_calls = []
        for aid in batch:
            events = list(grouped.get(aid, []))
            events.extend(_visible_messages(all_produced, aid))  # ← 关键！
            batch_calls.append(self._call_agent(aid, events))
        results = await asyncio.gather(*batch_calls)  # 批次内并发
        for produced in results:
            all_produced.extend(produced)
    return all_produced
```

**关键机制**：
- `_visible_messages(all_produced, aid)` 会把**前面批次产生的消息**注入到当前 agent 的输入
- 这意味着：如果 Alice 在第一个批次，Bob 在第二个批次，Bob 能看到 Alice 的 broadcast

#### 3.3 消息可见性 (base.py:354-358)

```python
def _visible_messages(produced: list[BaseEvent], agent_id: AgentId) -> list[BaseEvent]:
    return [
        e for e in produced
        if isinstance(e, MessageEvent) 
        and e.sender != agent_id  # 不看自己的消息
        and e.visible_to(agent_id)  # 检查是否可见
    ]
```

## 问题诊断

### 为什么两个 agent 同时行动？

**场景重现**：

**Tick 1** (初始任务广播)
- 用户发送 `MessageEvent(to="*", content="需要打水")`
- `DeliverToRecipients` 策略将消息路由给 Alice 和 Bob
- `Shuffled` 策略随机决定顺序，假设是 `[alice, bob]`

**批次 1: Alice**
```python
events = [MessageEvent(sender="user", content="需要打水")]
# all_produced 此时为空，所以 Alice 看不到任何其他消息
```
- Alice 调用 `inspect_world`
- Alice 发送 `broadcast("我去吧，你在 home 等我。")`
- Alice 调用 `move_to(well)`

**批次 2: Bob**
```python
events = [
    MessageEvent(sender="user", content="需要打水"),  # 初始消息
    MessageEvent(sender="alice", content="我去吧，你在 home 等我。")  # ← Alice 的 broadcast
]
```

**理论上 Bob 应该能看到 Alice 的消息！**

### 但为什么实际上没有协调？

查看日志时间戳：
```
18:27:51 alice inspect_world
18:27:53 alice broadcast
18:27:55 alice move_to

18:28:05 bob inspect_world  ← 10秒后
18:28:07 bob broadcast
18:28:10 bob move_to
```

**问题在于**：Bob 的第一个动作是 `inspect_world`，而不是处理 Alice 的消息！

### 根本原因：ReactAgent 的执行模式

ReactAgent 在一个 `on_events` 调用中会：
1. 接收所有输入事件
2. 进入 ReAct 循环（Think → Act → Observe）
3. 执行多个工具调用（max_iterations=4）
4. 返回产生的所有事件

**关键问题**：
- Alice 的 broadcast 虽然在同一个 tick 内被 Bob 接收
- 但 Bob 的 ReAct 循环可能已经在第一次 Think 时决定了行动计划
- LLM 可能在看到 Alice 的消息后，仍然决定"我也去"

## 解决方案

### 方案 1: 使用 Sequential 调度 + 强制等待确认

修改 `role_agents.py`：

```python
from easyagent.runtime.policies import Sequential  # 替换 Shuffled

runtime = LabTickRuntime(
    agents={"alice": alice, "bob": bob},
    step_policy=DeliverToRecipients(),
    stop_policy=AnyOf([
        StopWhenIdle(grace_steps=5),  # 增加 grace_steps
        StopAfterTicks(max_ticks=settings().lab_max_ticks_per_run),
    ]),
    dispatcher=dispatcher,
    tick_interval_ms=settings().lab_tick_interval_ms,
    name="lab",
)

# 覆盖 schedule_policy
runtime._schedule_policy = Sequential()  # 固定顺序：alice 先，bob 后
```

**优点**：
- Alice 总是先执行，Bob 总能看到 Alice 的决策
- 确定性行为，易于调试

**缺点**：
- 失去了随机性，不够"自然"

### 方案 2: 减少 max_iterations，增加 tick 交互

修改 `role_agents.py:64, 72`：

```python
alice = ReactAgent(
    model=model,
    name="alice",
    tool_manager=LabToolManager(discover_builtin=False),
    tools=make_tools(),
    system_prompt=PROMPT_TEMPLATE.format(self_name="Alice", peer_name="Bob"),
    max_iterations=1,  # ← 从 4 改为 1，每次只执行一个工具
)
bob = ReactAgent(
    model=model,
    name="bob",
    tool_manager=LabToolManager(discover_builtin=False),
    tools=make_tools(),
    system_prompt=PROMPT_TEMPLATE.format(self_name="Bob", peer_name="Alice"),
    max_iterations=1,  # ← 从 4 改为 1
)
```

**原理**：
- 每个 agent 每次只执行一个工具调用
- 强制更频繁的 tick 交互
- Bob 在 Alice broadcast 后的下一个 tick 才会行动

**优点**：
- 更细粒度的交互
- 保持 Shuffled 的随机性

**缺点**：
- 增加 tick 数量，可能变慢

### 方案 3: 使用 Parallel 调度 + 添加协调工具

```python
from easyagent.runtime import ParallelRuntime

runtime = ParallelRuntime(  # 使用并行 runtime
    agents={"alice": alice, "bob": bob},
    step_policy=DeliverToRecipients(),
    stop_policy=AnyOf([...]),
    dispatcher=dispatcher,
    tick_interval_ms=settings().lab_tick_interval_ms,
    name="lab",
)
```

然后在 `world_tools.py` 中添加任务认领工具：

```python
class ClaimTask(WorldTool):
    """认领任务 - 原子操作，只有一个 agent 能成功"""
    
    def execute(self, task_id: str) -> str:
        result = self._dispatcher.submit(
            intent="claim_task",
            actor=self.agent_id,
            payload={"task_id": task_id}
        )
        return f"queued: claim_task({task_id})"
```

在 `projection.py` 中实现原子认领逻辑。

**优点**：
- 真正的并发，更真实
- 通过原子操作避免冲突

**缺点**：
- 需要修改 world 状态结构
- 实现复杂度高

### 方案 4: 修改 system prompt - 添加"等待确认"规则

在 `PROMPT_TEMPLATE` 中添加：

```python
协作规则：
  1) 先 inspect_world 看现状；
  2) 商量谁去搬水；只能有一人去，另一人在 home 等；
  3) 如果你主动提出去执行，必须等待对方的确认 broadcast 后再 move_to；
  4) 如果对方已经提出去执行，你应该 broadcast 确认并等待；
  5) 志愿者依次执行 move_to(well) → pickup_water → move_to(reservoir) → deliver_water；
  6) 没事干就直接调 end，不要无意义寒暄；
  7) 一次回合 (一个 tool turn) 最好只做一步，留时间让世界状态推进。
```

**优点**：
- 最简单，不改代码
- 依赖 LLM 理解和遵守规则

**缺点**：
- 不可靠，LLM 可能不遵守
- 需要反复调试 prompt

## 推荐方案

**立即实施：方案 2 (max_iterations=1) + 方案 4 (改进 prompt)**

```python
# role_agents.py

PROMPT_TEMPLATE = """\
你是 {self_name}。你和另一位同事 {peer_name} 在同一个房间 (home)。

世界里只有三个地点：home（集合点）、well（井）、reservoir（水库）。
你们的目标：当用户或同事提到水库需要补水时，协作把井里的水搬到水库。

可用工具的语义（type 字段是产品分类，对模型透明）：
  - inspect_world (intro): 任何时候想了解世界状态都先调它
  - broadcast / whisper (comm): 商量阶段用
  - move_to (world): 走到目标 (home / well / reservoir)
  - pickup_water (world): 必须先 move_to(well)
  - deliver_water (world): 必须先 move_to(reservoir) 且手里有水

协作规则：
  1) 先 inspect_world 看现状；
  2) 商量谁去搬水；只能有一人去，另一人在 home 等；
  3) 如果你主动提出去执行，必须等待对方的确认 broadcast 后再 move_to；
  4) 如果对方已经提出去执行，你应该立即 broadcast 确认；
  5) 志愿者依次执行 move_to(well) → pickup_water → move_to(reservoir) → deliver_water；
  6) 没事干就直接调 end，不要无意义寒暄；
  7) 每次只执行一个工具调用，给对方响应的机会。
"""

alice = ReactAgent(
    model=model,
    name="alice",
    tool_manager=LabToolManager(discover_builtin=False),
    tools=make_tools(),
    system_prompt=PROMPT_TEMPLATE.format(self_name="Alice", peer_name="Bob"),
    max_iterations=1,  # ← 关键修改
)
bob = ReactAgent(
    model=model,
    name="bob",
    tool_manager=LabToolManager(discover_builtin=False),
    tools=make_tools(),
    system_prompt=PROMPT_TEMPLATE.format(self_name="Bob", peer_name="Alice"),
    max_iterations=1,  # ← 关键修改
)
```

**为什么这样有效**：
1. `max_iterations=1` 强制每个 agent 每次只执行一个动作
2. Shuffled 调度保证后执行的 agent 能看到先执行 agent 的输出
3. 改进的 prompt 明确要求"等待确认"
4. 每个 tick 只有一个动作，给 LLM 更多机会观察和调整

**测试建议**：
1. 先测试 `max_iterations=1` 的效果
2. 如果还有问题，再切换到 `Sequential()` 调度
3. 监控日志中的 tick 顺序和消息传递
