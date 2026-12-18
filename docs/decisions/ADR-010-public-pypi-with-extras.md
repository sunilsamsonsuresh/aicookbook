# ADR-010: Public release on PyPI, with optional extras

**Status:** Accepted
**Date:** 2026-12-15

## Context

The SDK is for any project. Users must be able to add it to `requirements.txt`. Not every app needs every library: an app that only calls a model should not install LangGraph and Phoenix tools.

## Decision

- Publish to the **public PyPI** as `aicookbook`. The name was free on 2026-12-15. Check again before the first upload.
- Publish to **TestPyPI** first, then to PyPI.
- Split the libraries into **extras** (optional groups): `[data]`, `[safety]`, `[agents]`, `[llmops]` and `[all]`. The list is fixed in A1. (`[mlops]` was removed on 2026-12-17, see ADR-009.)
- **No business words** in the SDK (for example no insurance words). It is for any project.
- Version 0.x until a real app uses it. Then 1.0.0.

## Options considered

| Option | Why not chosen |
|---|---|
| Private feed (Azure Artifacts, as aikit) | Only people with access can install it |
| One install with every library | Large installs and more libraries to review |
| **Public PyPI + extras** | **Chosen** |

## Consequences

**Good**
- `pip install aicookbook` works for anyone.
- Apps install only what they use.

**Cost**
- The repo is public: no private names, IDs, emails or keys in it.
- A missing extra must give a clear error with the install command.
