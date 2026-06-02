---
name: perovskite-mcp-doc-writer
description: Generate and maintain work documents for a Perovskite Agent Lab MCP project. Use this skill when asked to summarize MCP tool interfaces, completed modules, scientific toolchains, mock vs real backends, tests, and future integration plans.
---

# Perovskite MCP Documentation Writer

## Purpose

This skill helps generate structured work documents for a Perovskite Agent Lab MCP project. It should inspect the repository, summarize implemented MCP tools, describe toolchains, map tools to scientific questions, identify mock-only interfaces, and propose future integration steps.

## When to Use

Use this skill when the user asks for:
- MCP work document
- tool interface documentation
- summary of completed MCP modules
- scientific workflow chain documentation
- mock vs real backend inventory
- test and validation summary
- Claude Code handoff document
- Agent Lab integration plan

## Expected Output

Generate or update:

`docs/perovskite_agent_lab_mcp_work_document.md`

The document must include:

1. Project Overview
2. Completed Work Summary
3. MCP Module Inventory
4. Tool Interface Table
5. Scientific Workflow Chains
6. Toolchain Purposes
7. Mock-only Tools
8. Lightweight Real Computation Tools
9. Adapter and Future Backend Plan
10. Test Coverage Summary
11. How to Use the MCP Tools
12. Next Development Priorities

## Repository Inspection Rules

Inspect these locations if they exist:

- `src/perovskite_mcp/tools/`
- `src/perovskite_mcp/adapters/`
- `src/perovskite_mcp/server.py`
- `src/perovskite_mcp/schemas.py`
- `src/perovskite_mcp/utils.py`
- `tests/`
- `README.md`
- `pyproject.toml`

For each tool, extract:
- module name
- function name
- purpose from docstring
- input parameters
- output fields
- whether it is mock-only
- future backend
- whether there is a corresponding test

## Scientific Workflow Categories

Group tools into:

1. Literature Parsing and Reverse Recipe Engineering
2. Materials Design and Thermodynamic Screening
3. Mechanism Analysis
4. Characterization and Prediction
5. Device Simulation and Stability
6. Robotic / Self-driving Experimentation
7. Data Management and Provenance
8. Manuscript and Evidence Table Generation

## Writing Style

- Use clear technical Chinese.
- Avoid exaggerated claims.
- Clearly separate implemented features, mock features, and future integrations.
- Do not claim that a tool performs real DFT, real robotic control, or real database query unless the code actually does so.

## Safety Rules

For any tool involving:
- DFT job submission
- HPC queue
- robot control
- heating
- liquid handling
- lead salts
- organic solvents
- lasers
- electrical instruments

mark it as:
> "mock-only at MVP stage; real execution requires human approval, permission control, logging, and safety interlocks."

## Required Tables

The final work document must include:

### Table 1. MCP Module Summary
Columns:
- Module
- Scientific Domain
- Implemented Tools
- Main Purpose
- Mock Status
- Future Backend

### Table 2. Tool Interface Inventory
Columns:
- Tool Name
- Module
- Inputs
- Outputs
- Current Implementation
- Future Backend
- Test Status

### Table 3. Scientific Toolchains
Columns:
- Toolchain
- Scientific Question
- Tools Involved
- Input
- Output
- Agent Lab Role

### Table 4. Mock vs Real Computation
Columns:
- Tool
- Current Status
- Why Mock
- What Is Needed for Real Integration
- Risk Level

### Table 5. Next Integration Priority
Columns:
- Priority
- Backend / Library
- Target MCP Tools
- Expected Value
- Difficulty

## Templates

Use templates from the `templates/` directory if available.
If templates are missing, create them.

## Final Checklist

Before finishing, verify:
- `docs/perovskite_agent_lab_mcp_work_document.md` exists.
- It contains all required sections.
- It includes tables for module summary, tool inventory, scientific toolchains, mock status, and next steps.
- It does not overstate mock functionality.
- It gives clear instructions for how to run tests and MCP server.
