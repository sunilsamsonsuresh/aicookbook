# ADR-007: Unit tests with fakes; real Azure checks are optional

**Status:** Accepted
**Date:** 2026-12-15

## Context

The SDK is public. Anyone must be able to run its tests, with no Azure account. But only a call to real Azure proves the code works on Azure.

## Decision

Two kinds of checks:

| Kind | Needs Azure? | Who runs it | Where |
|---|---|---|---|
| Unit tests with **fakes** (objects that act like the real clients) | No, and no network | Anyone, with `pytest` | `tests/` |
| **Real checks** | Yes, the user's own subscription | The user, by hand | `integration_checks/` |

For each real check: create the resources with Bicep (`what-if` first), run the check, delete the resources the same day.

## Options considered

| Option | Why not chosen |
|---|---|
| Unit tests only | Cannot prove the code works on real Azure |
| Real checks in every test run | Needs an Azure account and costs money. Anyone else cannot run the tests |
| **Fakes + optional real checks** | **Chosen.** Fast, free tests for everyone, plus proof on Azure when needed |

## Consequences

**Good**
- Tests are fast, free and run anywhere.
- Each release note can say exactly which real checks passed.

**Cost**
- A fake can differ from the real service. Real checks catch this.
- Real checks cost a few cents each time.
