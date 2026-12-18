# ADR-005: Shared modules at the top, Azure modules in `azure/`

**Status:** Accepted
**Date:** 2026-12-15

## Context

Some modules call Azure services (models, search, database). Others do not depend on any cloud (settings, logs, tracing with Phoenix, agents with LangGraph). We need a folder layout that shows this.

## Decision

```
src/aicookbook/
├── settings.py, logs.py, tracing.py, agents.py,
│   evaluation.py, prompts.py, feedback.py   ← no cloud
└── azure/
    identity.py, models.py, search.py, storage.py, documents.py,
    database.py, secrets.py, safety.py, audit.py           ← Azure
```

Apps import like this: `from aicookbook.azure import models`.

## Options considered

| Option | Why not chosen |
|---|---|
| All modules in one flat folder | Hides which modules need Azure. Adding another cloud later would break imports |
| **Shared at the top, Azure in `azure/`** | **Chosen.** Clear, and a door stays open for another cloud with the same function names |

## Consequences

**Good**
- The folder tells you which modules need Azure.
- Another cloud can be added later as a new folder, with the same function names.

**Cost**
- Import paths are one level longer.
