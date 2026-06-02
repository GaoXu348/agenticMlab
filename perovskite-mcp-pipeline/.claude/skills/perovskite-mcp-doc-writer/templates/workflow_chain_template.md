# Scientific Workflow Chain

> 使用此模板记录每条科学工作流链: 回答什么科学问题, 经过哪些工具, 输入什么, 输出什么, 在 Agent Lab OS 中扮演什么角色。

---

## 工作流链: {{WORKFLOW_CHAIN_NAME}}

### 科学问题

{{SCIENTIFIC_QUESTION}}

本工作流链要回答的核心科学问题是: {{QUESTION_DESCRIPTION}}

### 工具链

```
{{TOOL_1}} → {{TOOL_2}} → {{TOOL_3}} → ... → {{TOOL_N}}
```

| Step | Tool | Purpose | Input Source | Output |
|------|------|---------|-------------|--------|
| 1 | `{{TOOL_1}}` | {{PURPOSE_1}} | User provides {{INPUT_1}} | {{OUTPUT_1}} |
| 2 | `{{TOOL_2}}` | {{PURPOSE_2}} | Receives {{INPUT_2}} from step 1 | {{OUTPUT_2}} |
| 3 | `{{TOOL_3}}` | {{PURPOSE_3}} | Receives {{INPUT_3}} from step 2 | {{OUTPUT_3}} |
| ... | ... | ... | ... | ... |
| N | `{{TOOL_N}}` | {{PURPOSE_N}} | Receives {{INPUT_N}} from step N-1 | {{OUTPUT_N}} |

### 数据流

```
User Input: {{USER_INPUT}}
    │
    ▼
┌──────────────────────────────────────────────────────┐
│ {{TOOL_1}}                                           │
│   → {{INTERMEDIATE_1}}                               │
└──────────────────────────────────────────────────────┘
    │
    ▼
┌──────────────────────────────────────────────────────┐
│ {{TOOL_2}}                                           │
│   → {{INTERMEDIATE_2}}                               │
└──────────────────────────────────────────────────────┘
    │
    ▼
  ... (continued) ...
    │
    ▼
┌──────────────────────────────────────────────────────┐
│ {{TOOL_N}}                                           │
│   → Final Output: {{FINAL_OUTPUT}}                   │
└──────────────────────────────────────────────────────┘
```

### 输入

| Input | Provider | Format |
|-------|----------|--------|
| {{INPUT_FIELD_1}} | User / upstream tool | {{FORMAT}} |

### 输出

| Output | Consumer | Format |
|--------|----------|--------|
| {{OUTPUT_FIELD_1}} | Downstream tool / user / Agent Lab | {{FORMAT}} |

### Agent Lab 角色

本工作流链在 Agent Lab OS 中扮演 {{ROLE}} 角色:

- **触发条件**: {{TRIGGER_CONDITION}}
- **前置条件**: {{PRECONDITIONS}}
- **后置动作**: {{POST_ACTIONS}}
- **决策支持**: {{DECISION_SUPPORT}}

### 当前实现状态

| Aspect | Status |
|--------|--------|
| 所有工具已实现 | {{ALL_IMPLEMENTED}} |
| 端到端可运行 | {{E2E_RUNNABLE}} |
| Mock 工具数 | {{N_MOCK}} |
| 真实计算工具数 | {{N_REAL}} |
| 待接入外部后端 | {{N_PENDING_BACKENDS}} |

### 未来升级路径

当 Phase 2 外部后端就绪后，mock 工具将替换为:
- `{{MOCK_TOOL}}` → {{REAL_BACKEND}} ({{ADAPTER}})

---

*模板版本: 1.0*
