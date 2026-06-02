# Tool Interface Inventory

> 使用此模板记录每个 MCP 工具的完整接口信息。

---

## 工具接口表

| Field | Description |
|-------|-------------|
| Tool Name | MCP 工具名称 (函数名或类名) |
| Module | 所属 Python 模块路径 |
| Category | 科学分类 (materials_design / mechanism / characterization_prediction) |
| Architecture | class_based 或 async_function |
| Signature | 完整函数签名或类构造函数 |
| Description | 工具用途 (从 docstring 提取) |
| Phase | 1 (mock) 或 2+ (real backend) |

---

## 输入参数

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| {{PARAM_NAME}} | {{TYPE}} | {{REQUIRED}} | {{DEFAULT}} | {{DESCRIPTION}} |

---

## 输出字段

| Field | Type | Description |
|-------|------|-------------|
| success | bool | 执行是否成功 |
| tool | str | 工具名称 |
| data.{{FIELD}} | {{TYPE}} | {{DESCRIPTION}} |
| warnings | list[str] | 警告信息 |
| next_actions | list[str] | 建议的下一步工具调用 |

---

## 实现状态

| Aspect | Status |
|--------|--------|
| Current Implementation | mock_only / real_calculation |
| Mock Data Source | 确定性模拟数据 / 硬编码参考数据 |
| External Dependencies | None / pymatgen / SMACT / API key |
| Future Backend | Adapter class name in adapters/ |
| Corresponding Test | TestClassName in tests/ |

---

## 示例调用

```python
# 示例代码
import asyncio
from {{MODULE}} import {{TOOL_NAME}}

result = asyncio.run({{TOOL_NAME}}({{SAMPLE_PARAMS}}))
print(result["data"])
```

---

## 注意事项

- {{LIMITATION_1}}
- {{LIMITATION_2}}
