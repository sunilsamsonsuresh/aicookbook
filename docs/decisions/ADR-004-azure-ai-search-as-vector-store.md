# ADR-004: Azure AI Search as the vector store

**Status:** Accepted
**Date:** 2026-12-15

## Context

Agents need to find relevant documents by meaning (vectors) and by exact words. This needs a vector store. We looked at an open-source vector database (Qdrant) and at Azure AI Search.

## Decision

Use **Azure AI Search**. It stores vectors, finds the nearest meaning, and runs hybrid search (exact words + meaning) in one query.

Hybrid search asks the vector part for k = 50 results, then returns the `top` results. aikit used k = 3 and missed a relevant document.

## Options considered

| Option | Why not chosen |
|---|---|
| Qdrant (open source) | No Entra ID sign-in. On Azure it would need an API key (against ADR-001) |
| pgvector on Azure PostgreSQL | Supports Entra ID, but costs money each month |
| **Azure AI Search** | **Chosen.** Entra ID sign-in, built-in hybrid search, Free tier |

## Consequences

**Good**
- No keys. Roles: Search Service Contributor (create an index) and Search Index Data Contributor (load and search).
- $0 on the Free tier.

**Cost**
- Only 1 Free service per subscription.
- Not open source. Apps that want another vector store must write their own search function.
