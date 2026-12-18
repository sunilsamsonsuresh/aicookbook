# ADR-012: Document Intelligence reads PDFs

**Status:** Accepted
**Date:** 2026-12-15

## Context

`read_document(file_path)` must return the text of a PDF and the fields it finds, for example "Age: 24". Foundry has two document tools: Document Intelligence and Content Understanding (docs check: design note section 11, A4).

## Decision

1. Use **Document Intelligence**, model `prebuilt-layout`, with the key-value pairs feature. Library: `azure-ai-documentintelligence` (in the `[data]` extra).
2. Sign in with the shared credential (ADR-001). Setting: `AICOOKBOOK_DOCUMENTS_ENDPOINT`, for example `https://<resource>.cognitiveservices.azure.com/`.
3. For custom fields, an app sends the text to `get_structured_answer()` with its own Pydantic shape. This works with any model in Foundry (ADR-011).

## Options considered

| Option | Why not chosen |
|---|---|
| Content Understanding | Needs gpt-4.1 or gpt-4.1-mini plus text-embedding-3-large deployments, and a one-time "default models" step. Costs model tokens on top of the page price |
| **Document Intelligence** | **Chosen.** No model deployment needed, price per page only, mature library. Finds "Age: 24" as a key-value pair |

## Still unverified

That Document Intelligence runs on the same Foundry resource as the models (real check in C1).
