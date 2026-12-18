# ADR-008: LangChain agents on LangGraph, with a step limit and human approval

**Status:** Accepted
**Date:** 2026-12-15

## Context

Agents call tools in a loop until they finish. By default, a LangChain agent stops only after 9,999 steps, so a loop can run up a large bill. Some tool calls need a person to approve them first.

## Decision

- `build_agent()` uses LangChain's `create_agent`, which runs on **LangGraph**.
- Every agent has a **step limit**: `max_steps`, default 10. At the limit, `run_agent()` raises a clear error.
- Every agent keeps **memory per conversation** (a `conversation_id`), so it can pause and go on later.
- Tools in `tools_needing_approval` make the agent **pause for a person**. `resume_agent()` gives the person's decision.
- No multi-agent systems in v0.1.

## Options considered

| Option | Why not chosen |
|---|---|
| Write our own agent loop | More code to test. LangGraph already handles memory and pauses |
| Another agent framework | LangGraph is known from aikit, and Phoenix traces it automatically |
| **LangChain `create_agent` on LangGraph** | **Chosen** |

## Consequences

**Good**
- No runaway loops.
- The AI recommends. A person can approve or stop a step.

**Cost**
- LangChain and LangGraph change often. Check the docs at the start of A7 and A8.
- Memory is in the app's process for v0.1. It is lost when the app stops. A stored memory can come later.
