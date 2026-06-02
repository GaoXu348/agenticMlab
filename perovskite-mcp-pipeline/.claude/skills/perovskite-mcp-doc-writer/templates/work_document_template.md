# Perovskite Agent Lab MCP — 工作文档

> 自动生成于: {{GENERATION_DATE}}
> 工具总数: {{TOTAL_TOOLS}}
> 模块数: {{TOTAL_MODULES}}
> 测试覆盖: {{TEST_COUNT}} tests

---

## 1. 项目概述

Perovskite Agent Lab MCP 是一个面向钙钛矿材料研究的模块化 MCP (Model Context Protocol) 工具封装 pipeline，
为 Agent Lab OS 提供标准化的科学计算接口。

**当前阶段**: Phase 1 (mock 与轻量真实计算)
**目标**: 58 个 MCP 工具覆盖材料设计、机理分析、表征预测三大科学域

---

## 2. 已完成工作摘要

| 类别 | 内容 | 状态 |
|------|------|------|
| 框架核心 | MCPBaseTool, ToolRegistry, UnifiedToolAdapter | 完成 |
| 工具实现 | 58 个 MCP 工具 (5 class-based + 53 async-function) | 完成 |
| 适配器 | 25 个外部工具/数据库/计算软件适配器 stub | 完成 |
| 测试 | 379 tests, 全部通过 | 完成 |
| Web 控制台 | FastAPI + 单文件前端, 13 条工作流链 | 完成 |
| 配置 | config/tools.yaml, 58 个工具注册 | 完成 |

---

## 3. MCP 模块清单

### Table 1. MCP Module Summary

| Module | Scientific Domain | Implemented Tools | Main Purpose | Mock Status | Future Backend |
|--------|-------------------|-------------------|-------------|-------------|----------------|
| {{MODULE_NAME}} | {{DOMAIN}} | {{N_TOOLS}} | {{PURPOSE}} | {{MOCK_STATUS}} | {{FUTURE_BACKEND}} |

*(Repeat for each module)*

---

## 4. 工具接口清单

### Table 2. Tool Interface Inventory

| Tool Name | Module | Inputs | Outputs | Current Implementation | Future Backend | Test Status |
|-----------|--------|--------|---------|----------------------|----------------|-------------|
| {{TOOL_NAME}} | {{MODULE}} | {{INPUTS}} | {{OUTPUTS}} | {{CURRENT_IMPL}} | {{FUTURE_BACKEND}} | {{TEST_STATUS}} |

*(Repeat for each tool)*

---

## 5. 科学工作流链

### Table 3. Scientific Toolchains

| Toolchain | Scientific Question | Tools Involved | Input | Output | Agent Lab Role |
|-----------|--------------------|----------------|-------|--------|----------------|
| {{TOOLCHAIN_NAME}} | {{QUESTION}} | {{TOOLS}} | {{INPUT}} | {{OUTPUT}} | {{ROLE}} |

*(Repeat for each workflow chain)*

---

## 6. 工具链作用说明

### 6.1 材料设计工具链

{{DESCRIPTION_OF_MATERIALS_DESIGN_TOOLCHAINS}}

### 6.2 机理分析工具链

{{DESCRIPTION_OF_MECHANISM_TOOLCHAINS}}

### 6.3 表征预测工具链

{{DESCRIPTION_OF_CHARACTERIZATION_TOOLCHAINS}}

---

## 7. Mock-only 工具

### Table 4. Mock vs Real Computation

| Tool | Current Status | Why Mock | What Is Needed for Real Integration | Risk Level |
|------|---------------|----------|-------------------------------------|------------|
| {{TOOL_NAME}} | mock_only | {{WHY_MOCK}} | {{WHAT_NEEDED}} | {{RISK}} |

**Mock 工具总计**: {{N_MOCK_TOOLS}}
**真实计算工具总计**: {{N_REAL_TOOLS}}

---

## 8. 轻量真实计算工具

以下工具执行确定性计算，不依赖外部软件或 API：

| Tool | Calculation Type | External Dependencies |
|------|-----------------|----------------------|
| {{TOOL_NAME}} | {{CALC_TYPE}} | None |

---

## 9. 适配器与未来后端计划

### Table 5. Adapter Inventory

| Adapter | Target Library/Tool | Replaces (Mock Tool) | Availability Probe | Phase |
|---------|--------------------|----------------------|--------------------|-------|
| {{ADAPTER_NAME}} | {{TARGET}} | {{REPLACES}} | {{PROBE}} | Phase 2 |

---

## 10. 测试覆盖总结

| 测试文件 | 测试数 | 覆盖模块 |
|----------|--------|----------|
| {{TEST_FILE}} | {{N_TESTS}} | {{MODULES_COVERED}} |

**总计**: {{TOTAL_TESTS}} tests, {{PASSED}} passed, {{FAILED}} failed

运行测试:
```bash
python -m pytest tests/ -v
```

---

## 11. 如何使用 MCP 工具

### 启动 MCP Server

```python
from perovskite_mcp.server import create_mcp_server
server = create_mcp_server()
server.run()
```

### 启动 Web 测试控制台

```bash
perovskite-console
# 打开 http://localhost:8080
```

### 编程调用

```python
from perovskite_mcp.tools.materials_design import compute_goldschmidt_tolerance_factor
import asyncio

result = asyncio.run(compute_goldschmidt_tolerance_factor(r_A=1.88, r_B=1.19, r_X=2.20))
print(result["data"]["tolerance_factor"])
```

---

## 12. 下一步开发优先级

### Table 6. Next Integration Priority

| Priority | Backend / Library | Target MCP Tools | Expected Value | Difficulty |
|----------|------------------|-----------------|----------------|------------|
| P0 | {{BACKEND}} | {{TOOLS}} | {{VALUE}} | {{DIFFICULTY}} |
| P1 | {{BACKEND}} | {{TOOLS}} | {{VALUE}} | {{DIFFICULTY}} |
| P2 | {{BACKEND}} | {{TOOLS}} | {{VALUE}} | {{DIFFICULTY}} |

---

*文档由 perovskite-mcp-doc-writer skill 自动生成/更新*
