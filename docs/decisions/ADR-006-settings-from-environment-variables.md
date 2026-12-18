# ADR-006: Settings from environment variables, checked at the start

**Status:** Accepted
**Date:** 2026-12-15

## Context

The SDK needs addresses such as the model endpoint and the search endpoint. In aikit, a missing setting showed only when a function ran, sometimes deep inside a request.

## Decision

- All settings come from **environment variables**. No config file and no `.env` file.
- Each function reads its settings when it runs.
- `check_settings(names)` checks a list of settings at the start of the app, and raises **one error that lists every missing setting** with an example value.
- The one secret (`PHOENIX_API_KEY`) lives in the macOS Keychain or Key Vault, never in a file.

## Options considered

| Option | Why not chosen |
|---|---|
| A config file (YAML, `.env`) | Someone can commit it with a secret in it |
| Settings as function arguments only | Every call site must pass the same values |
| **Environment variables + `check_settings()`** | **Chosen.** Same code on a laptop and in Azure. Fails early and clearly |

## Consequences

**Good**
- No secrets in git.
- One clear error list at the start, not one error at a time.

**Cost**
- The user must set the variables before running. The README lists them.
