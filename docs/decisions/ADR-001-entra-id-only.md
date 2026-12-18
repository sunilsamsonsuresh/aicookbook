# ADR-001: Entra ID sign-in only, with one shared credential

**Status:** Accepted
**Date:** 2026-12-15

## Context

Apps need to sign in to Azure services. API keys are easy, but a key can leak through git, logs or screenshots, and it does not show *who* made a call. The earlier SDK (aikit) used Entra ID, but made a new credential for each client: 11 sign-ins for one request.

## Decision

- All Azure sign-in goes through **Entra ID** (Microsoft's identity service), with `DefaultAzureCredential`. It finds the right identity: your `az login` on a laptop, a managed identity in Azure.
- There is **no option for API keys**.
- The SDK makes **one credential** on the first call to `get_credential()` and shares it with every Azure function.
- The SDK holds **no credentials**. Each user brings their own Azure sign-in.

## Options considered

| Option | Why not chosen |
|---|---|
| API keys, with Entra ID as an option | Keys leak. Two ways to sign in means two things to test and review |
| A new credential for each client (aikit) | 11 sign-ins per request. Slow |
| **Entra ID only, one shared credential** | **Chosen.** Secure, and 1 sign-in per app |

## Consequences

**Good**
- No secrets in code, settings or git.
- Azure roles decide who can do what (for example Foundry User to call models).

**Cost**
- Each user must give their identity the right Azure roles. The README and each real check list the roles needed.
- Services that do not support Entra ID cannot be used (one reason for ADR-004).
