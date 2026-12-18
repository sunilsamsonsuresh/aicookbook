# ADR-011: Models from any provider, through Microsoft Foundry

**Status:** Accepted
**Date:** 2026-12-15

## Context

Microsoft Foundry has models from many providers: OpenAI, Anthropic (Claude), DeepSeek, Meta (Llama), Mistral, xAI (Grok) and others. A user can deploy any of them. The earlier SDK (aikit) could only call OpenAI models.

Docs check (2026-12-15): Foundry offers **two API styles**. Which one a model uses depends on its provider.

| API style | Models | Endpoint on the Foundry resource | Python client |
|---|---|---|---|
| **OpenAI-compatible** | OpenAI models, and "Foundry Models sold by Azure" such as DeepSeek, Llama, Grok and Mistral | `https://<resource>.services.ai.azure.com/openai/v1/` | `openai.OpenAI` |
| **Anthropic** | Claude models | `https://<resource>.services.ai.azure.com/anthropic/` | `anthropic.AnthropicFoundry` |

Both styles use the same Entra ID sign-in: a token with the scope `https://ai.azure.com/.default`, and the **Foundry User** role. Both take the **deployment name** in the `model` field.

## Decision

1. **One setting for the Foundry resource:** `AICOOKBOOK_FOUNDRY_ENDPOINT`, for example `https://<resource>.services.ai.azure.com`. The SDK adds `/openai/v1/` or `/anthropic/` itself.
2. **The user says which API style a deployment uses:** `api="openai"` (the default) or `api="anthropic"`. A deployment name alone cannot tell us, because users can choose any name.
3. **Raw clients, one for each style** (thin wrappers, ADR-002):
   - `get_openai_client()` returns `openai.OpenAI` for OpenAI, DeepSeek, Llama, Grok, Mistral and other OpenAI-compatible models.
   - `get_anthropic_client()` returns `anthropic.AnthropicFoundry` for Claude models.
4. **LangChain models for both styles** come from Microsoft's `langchain-azure-ai` package: `AzureAIOpenAIApiChatModel` and `AzureAIAnthropicChatModel`. `get_chat_model(deployment, api)` picks the right one.
5. **Reasoning effort is optional.** `reasoning_effort=None` means "use the model's own default". When it is set, the SDK sends it in the form each API style expects. Models that do not reason may refuse it (checked in A2).
6. **Tracing for both styles:** Phoenix tracers for `openai`, `anthropic` and LangChain (ADR-003).
7. **Embeddings use the OpenAI-compatible style only.** Claude has no embedding model.

## Options considered

| Option | Why not chosen |
|---|---|
| OpenAI client only (aikit) | Cannot call Claude, which needs the Anthropic Messages API |
| `azure-ai-inference` (one client for all models) | Still a beta (1.0.0b9). Microsoft's docs now point to the OpenAI v1 endpoint and to the Anthropic endpoint |
| Guess the API style from the deployment name | Users choose their own deployment names. A wrong guess gives a confusing error |
| A different SDK function for each provider | Many functions that do the same job. Hard to switch models |
| **Two API styles, chosen with one argument** | **Chosen.** Covers every provider in Foundry with two clients |

## Consequences

**Good**
- An app can switch from an OpenAI model to DeepSeek, Llama or Claude by changing a deployment name and, for Claude, `api="anthropic"`.
- No API keys for any provider.

**Cost**
- Two client libraries (`openai` and `anthropic`) in the core install.
- `langchain-azure-ai` brings many libraries with it, so it sits in the `[agents]` extra.
- Features differ between models (structured answers, reasoning effort, tool calls). The SDK cannot hide every difference. The real checks in A2 test one model of each style.
