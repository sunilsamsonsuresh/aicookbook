# ADR-003: Phoenix for tracing and LLMOps

**Status:** Accepted
**Date:** 2026-12-15

## Context

An agentic app needs to show each step it took (tracing), and to manage prompts, judge answers, collect feedback and see cost (LLMOps). Using a different tool for each job adds setup and things to learn.

## Decision

Use **Arize Phoenix** for all of these:

| Job | Phoenix feature | SDK function |
|---|---|---|
| Tracing | OpenTelemetry traces, auto-tracing for `openai` (all OpenAI-compatible models), `anthropic` (Claude) and LangChain | `setup_tracing()`, `get_trace_id()` |
| Cost | Token counts and cost per trace | `get_trace_cost()` |
| Prompts with versions | Prompt management | `get_prompt()` |
| Model judges | Phoenix evals | `judge_answers()` |
| Feedback | Annotations on a trace | `record_feedback()` |

Phoenix runs in Docker on the laptop. **OpenTelemetry** is an open standard for traces, so the traces can go to another tool later.

## Options considered

| Option | Why not chosen |
|---|---|
| Azure Monitor / Application Insights only | Good for system health, weak for prompt and agent steps. No prompt or judge features |
| A different tool for each job | More setup, more to learn |
| **Phoenix** | **Chosen.** One open-source tool for all LLMOps jobs. Known from aikit |

## Consequences

**Good**
- One tool, one setting (`PHOENIX_COLLECTOR_ENDPOINT`).
- Works on any cloud and on a laptop.

**Cost**
- Phoenix in Docker has sign-in on by default. It needs `PHOENIX_API_KEY`, the one secret in the SDK settings.
- The Phoenix API changes often. Check the docs at the start of A6 and A8.
