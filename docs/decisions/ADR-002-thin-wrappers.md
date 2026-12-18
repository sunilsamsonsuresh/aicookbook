# ADR-002: Thin wrappers that return the normal library clients

**Status:** Accepted
**Date:** 2026-12-15

## Context

An SDK can hide the libraries behind its own functions (a **thick wrapper**), or only set them up and give them back (a **thin wrapper**). The earlier SDK (aikit) used thin wrappers, and it worked well.

## Decision

aicookbook is a thin wrapper.

- Where a library client exists, the function returns it, already set up (sign-in, endpoint, time limit, retries, tracing). Examples: `get_openai_client()` returns `openai.OpenAI`; `get_anthropic_client()` returns `anthropic.AnthropicFoundry`; `get_chat_model()` returns a LangChain chat model; `build_agent()` returns a LangChain agent.
- Where many apps need the same small job, the function does the job and returns plain dicts, lists or strings. Examples: `search()`, `save_record()`, `mask_pii()`.

## Options considered

| Option | Why not chosen |
|---|---|
| Thick wrapper (`aicookbook.chat(...)`) | We would copy every library feature. New features wait for our release. Apps are locked in |
| No SDK, only docs | Each app still writes its own sign-in, tracing and checks |
| **Thin wrapper** | **Chosen.** The SDK owns what must be the same. Apps keep the full library |

## Consequences

**Good**
- Apps can use every library feature on the day it is released.
- The library docs and examples still apply.
- No lock-in: an app can stop using aicookbook and keep most of its code.

**Cost**
- Apps also depend on the library APIs. `pyproject.toml` sets the supported version ranges.
- The SDK cannot add a step to every library call (for example PII masking). The app must call `mask_pii()` itself.
