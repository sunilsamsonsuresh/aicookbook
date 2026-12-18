# Design note: aicookbook v0.1

**Status:** Draft for v0.1.0. Names and arguments can still change until each phase builds them.
**Related:** [Problem statement](problem-statement.md), [Decisions](decisions/)

## 1. Summary

aicookbook is a Python SDK for agentic AI apps on Azure. It has **37 public functions** in **17 modules**. With them, an app can sign in once, call models from any provider in Microsoft Foundry (OpenAI, Anthropic Claude, DeepSeek, Llama, Mistral, Grok and others), search documents, read files, store records, check safety, run agents, trace every step, measure quality, and track ML models.

aicookbook is a **thin wrapper**: where it can, it returns the normal library client (for example `openai.OpenAI`). The app then uses that client in the normal way, and the library's own docs still apply.

## 2. Design goals

| Goal | What it means in practice |
|---|---|
| Secure by default | No API keys. Sign-in is Entra ID only. There is no option to turn it off |
| One sign-in | One shared credential for the whole app (aikit made 11 per request) |
| Fail early, fail clearly | `check_settings()` at the start lists every missing setting at once |
| Traced by default | One call to `setup_tracing()` traces every model, search and agent step |
| Safe retries | Retry only short-lived errors (429, timeouts). Every call has a time limit |
| Thin | Return library clients and plain dicts and lists. No new object types to learn |
| Readable | A Python beginner can read each file from top to bottom |

## 3. Modules and install

Shared modules sit at the top. Modules that call an Azure service sit in `aicookbook/azure/`.

| Module | Job | Phase |
|---|---|---|
| `aicookbook.settings` | Check all settings at the start | A1 |
| `aicookbook.logs` | Logs with a request ID | A1 |
| `aicookbook.azure.identity` | One shared Azure sign-in | A1 |
| `aicookbook.azure.models` | Models from any provider in Foundry: clients, chat model, structured answers, embeddings | A2 |
| `aicookbook.azure.search` | Index, load and hybrid search (AI Search) | A3 |
| `aicookbook.azure.storage` | Upload and download files (Blob Storage) | A4 |
| `aicookbook.azure.documents` | Read text and fields from a PDF (Foundry document tool) | A4 |
| `aicookbook.azure.database` | Save, get and find JSON records (Cosmos DB) | A5 |
| `aicookbook.azure.secrets` | Read a secret (Key Vault) | A5 |
| `aicookbook.tracing` | Traces, trace IDs, tokens and cost (Phoenix) | A6, A8 |
| `aicookbook.azure.safety` | Mask personal data, block harmful text and prompt attacks | A6, A8 |
| `aicookbook.azure.audit` | Record who or what decided, and why | A6 |
| `aicookbook.agents` | Agent with tools, step limit, memory and human approval (LangGraph) | A7, A8 |
| `aicookbook.evaluation` | Test sets with a match rate; model judges | A7, A8 |
| `aicookbook.prompts` | Load prompts by name and version (Phoenix) | A8 |
| `aicookbook.feedback` | Link user feedback to a trace (Phoenix) | A8 |

### Install with extras (draft, fixed in A1)

An **extra** is an optional group of libraries. `pip install "aicookbook[agents]"` adds the agent libraries. Apps install only what they use.

| Install | Adds | For modules |
|---|---|---|
| `aicookbook` | `openai`, `anthropic`, `azure-identity`, Phoenix tracing with the OpenAI and Anthropic tracers | settings, logs, identity, models, tracing |
| `aicookbook[data]` | AI Search, Blob, document tool, Cosmos DB, Key Vault libraries | search, storage, documents, database, secrets, audit |
| `aicookbook[safety]` | Azure Language and Content Safety libraries | safety |
| `aicookbook[agents]` | `langchain`, `langgraph`, `langchain-azure-ai` (LangChain models for every Foundry provider), the LangChain tracer | agents, `get_chat_model()` |
| `aicookbook[llmops]` | Phoenix client and evals | evaluation, prompts, feedback, tracing cost |
| `aicookbook[all]` | All of the above | all |

## 4. Rules every function follows

1. **One credential.** Every Azure function gets its sign-in from `get_credential()`. It is made once and shared.
2. **Settings from environment variables.** Read when the function runs. `check_settings()` can check them all at the start.
3. **Time limit and retries.** Every network call has a time limit (`AICOOKBOOK_TIMEOUT_SECONDS`, default 60). The SDK uses each library's own retries, with a growing wait between tries, and sets their number (`AICOOKBOOK_MAX_RETRIES`, default 3). The `openai` and `anthropic` clients retry only short-lived errors: 408, 409, 429, 5xx and lost connections.
4. **Traced.** Every call shows in Phoenix when `setup_tracing()` ran.
5. **Plain results.** Functions return library clients, or plain dicts, lists and strings.
6. **Internal names start with `_`.** Apps must not use them. We can change them at any time.

## 5. Public API

Each function has a one-sentence job. Settings are in section 6.

### 5.1 `aicookbook.settings` (A1)

| Function | Returns | Job |
|---|---|---|
| `check_settings(names)` | `None` | Checks that every setting in `names` is set, and raises one error that lists all missing ones with a hint for each. |

### 5.2 `aicookbook.logs` (A1)

| Function | Returns | Job |
|---|---|---|
| `setup_logging(app_name, level="INFO")` | `None` | Sets up logs so every line shows the time, the app name and the request ID. |
| `start_request(request_id=None)` | `str` | Sets the request ID for the current request (makes a new one if none is given) and returns it. |

### 5.3 `aicookbook.azure.identity` (A1)

| Function | Returns | Job |
|---|---|---|
| `get_credential()` | `DefaultAzureCredential` | Returns the one shared Azure credential for the whole app; makes it on the first call. |

### 5.4 `aicookbook.azure.models` (A2)

| Function | Returns | Job |
|---|---|---|
| `get_openai_client()` | `openai.OpenAI` | Returns a client for every model that uses the OpenAI-compatible API in Foundry (OpenAI, DeepSeek, Llama, Grok, Mistral and others), signed in with Entra ID, with time limit and retries set. |
| `get_anthropic_client()` | `anthropic.AnthropicFoundry` | Returns a client for Claude models in Foundry, signed in with Entra ID, with time limit and retries set. |
| `get_chat_model(deployment=None, api=None, reasoning_effort=None)` | LangChain chat model | Returns a chat model for LangChain and LangGraph for any Foundry deployment; picks the right class for the API style. |
| `get_structured_answer(question, answer_shape, instructions=None, deployment=None, api=None, reasoning_effort=None)` | an `answer_shape` object | Asks a model one question (with optional instructions) and returns its answer filled into a Pydantic model that the app gives; a refusal gives a clear error. |
| `make_embeddings(texts)` | `list[list[float]]` | Turns a list of texts into a list of vectors (1,536 numbers each for `text-embedding-3-small`). |

**Any provider, two API styles** ([ADR-011](decisions/ADR-011-any-model-provider-through-foundry.md)). Foundry models use one of two APIs:

| `api` | Models | Endpoint the SDK uses | Client | LangChain class (`langchain-azure-ai`) |
|---|---|---|---|---|
| `"openai"` (default) | OpenAI, DeepSeek, Llama, Grok, Mistral and other OpenAI-compatible models | `<AICOOKBOOK_FOUNDRY_ENDPOINT>/openai/v1/` | `openai.OpenAI` | `AzureAIOpenAIApiChatModel` |
| `"anthropic"` | Claude models | `<AICOOKBOOK_FOUNDRY_ENDPOINT>/anthropic/` | `anthropic.AnthropicFoundry` | `AzureAIAnthropicChatModel` |

- `deployment` is the deployment name in Foundry. If it is not given, the SDK reads `AICOOKBOOK_CHAT_DEPLOYMENT`.
- `api` is `"openai"` or `"anthropic"`. If it is not given, the SDK reads `AICOOKBOOK_CHAT_API`, and uses `"openai"` if that is not set. Any other value gives a clear error.
- `reasoning_effort` is `None` (the model's own default), `"low"`, `"medium"` or `"high"`. The SDK sends it in the form each API expects (OpenAI style: `reasoning_effort`; Anthropic style: `output_config={"effort": ...}`). A model that does not reason may refuse it.
- Embeddings use the OpenAI-compatible API only. Claude has no embedding model.

Example:

```python
from aicookbook.azure.models import get_chat_model

deepseek = get_chat_model(deployment="deepseek-v3-0324")              # api="openai" is the default
claude = get_chat_model(deployment="claude-sonnet-5-5", api="anthropic")
```

### 5.5 `aicookbook.azure.search` (A3)

| Function | Returns | Job |
|---|---|---|
| `create_index(index_name, filter_fields=None, vector_size=1536)` | `None` | Creates a search index with the fields `id`, `source`, `content`, `content_vector`, plus any filter fields; does nothing if it already exists. `vector_size` must match the embedding model (1,536 for text-embedding-3-small). |
| `load_documents(index_name, documents)` | `int` (chunks loaded) | Splits each document (`{"source": ..., "content": ...}`, plus any filter field values) into chunks, makes their vectors and loads them. |
| `search(index_name, query, top=3, filters=None)` | `list[dict]` | Runs a hybrid search (exact words + meaning, vector k = 50, or `top` if larger) and returns the `top` results as `{"source", "content", "score"}`. `filters` is a dict of text values, for example `{"category": "wildfire"}`; all must match. |

Chunks: about 2,000 characters with 200 characters of overlap (tuned in A3).

### 5.6 `aicookbook.azure.storage` (A4)

| Function | Returns | Job |
|---|---|---|
| `upload_file(container, file_path, blob_name=None)` | `str` (blob name) | Uploads a local file to a Blob Storage container. |
| `download_file(container, blob_name, file_path)` | `str` (file path) | Downloads a blob to a local file. |

### 5.7 `aicookbook.azure.documents` (A4)

| Function | Returns | Job |
|---|---|---|
| `read_document(file_path)` | `{"text": str, "fields": dict}` | Reads a PDF with Document Intelligence (`prebuilt-layout` with key-value pairs) and returns its text and the fields it found, for example `{"Age": "24"}`. |

Tool: Document Intelligence (ADR-012). For custom fields, send the text to `get_structured_answer()`.

### 5.8 `aicookbook.azure.database` (A5)

| Function | Returns | Job |
|---|---|---|
| `save_record(container, record)` | `dict` | Saves (creates or replaces) a JSON record; the record must have an `id`. |
| `get_record(container, record_id, partition_key=None)` | `dict` or `None` | Returns one record, or `None` if it does not exist. `partition_key=None` means the partition key is the `id`. |
| `find_records(container, filters=None, top=100)` | `list[dict]` | Returns records where each field equals its value in `filters`, for example `{"status": "open"}`. |

`find_records` builds a query with parameters, never by joining strings, so a value cannot change the query.

### 5.9 `aicookbook.azure.secrets` (A5)

| Function | Returns | Job |
|---|---|---|
| `get_secret(name)` | `str` | Reads one secret from Key Vault; the value is never logged. |

### 5.10 `aicookbook.tracing` (A6, A8)

| Function | Returns | Job |
|---|---|---|
| `setup_tracing(app_name)` | `None` | Connects the app to Phoenix and turns on auto-tracing for every installed client: `openai` (all OpenAI-compatible models), `anthropic` (Claude), and LangChain and LangGraph. |
| `trace_request(name)` | a `with` block | Starts one trace for one request. Every model, search and agent step inside the `with` block joins this trace. Adds the request ID to it. |
| `get_trace_id()` | `str` or `None` | Returns the ID of the current trace (inside `trace_request`), so audit records and feedback can point to it. `None` outside a trace. |
| `get_trace_cost(trace_id, prices)` (A8) | `{"input_tokens", "output_tokens", "cost_usd", "models_without_price"}` | Adds up the tokens of every model call in one trace (from Phoenix) and the cost from your price list, for example `{"gpt-5-mini": {"input_per_million": 0.25, "output_per_million": 2.00}}`. A model not in the list: tokens counted, cost not, and its name listed. |

### 5.11 `aicookbook.azure.safety` (A6, A8)

| Function | Returns | Job |
|---|---|---|
| `mask_pii(text)` | `{"masked_text": str, "categories": list[str]}` | Replaces personal data with labels, for example "John Smith, 12 Oak Street" → "[NAME], [ADDRESS]". |
| `check_content(text, block_at_severity=4)` | `{"allowed": bool, "categories": dict}` | Checks text for hate, self-harm, sexual and violent content. Not allowed if any severity is `block_at_severity` or more (0, 2, 4 or 6). |
| `check_prompt_attack(text, documents=None)` (A8) | `{"attack_found": bool}` | Checks a user message (and any documents) for prompt attacks with Prompt Shields. |

### 5.12 `aicookbook.azure.audit` (A6)

| Function | Returns | Job |
|---|---|---|
| `write_audit_record(action, decided_by, details, versions=None)` | `dict` | Saves an audit record with the time (UTC), request ID, trace ID, who decided (`"ai"` or a person), what was decided, and the model and prompt versions. |

Audit records are only added, never changed.

### 5.13 `aicookbook.agents` (A7, A8)

| Function | Returns | Job |
|---|---|---|
| `build_agent(chat_model, tools, system_prompt, max_steps=10, tools_needing_approval=None)` | LangChain agent | Builds a tool-calling agent that stops after `max_steps`, keeps memory per conversation, and pauses before any tool in `tools_needing_approval` (A8). |
| `run_agent(agent, message, conversation_id=None)` | `dict` | Runs the agent on one message and returns `{"status": "done", "answer": ...}` or `{"status": "waiting_for_approval", ...}`. |
| `resume_agent(agent, conversation_id, approved, reason="")` (A8) | `dict` | Gives the person's decision to a paused agent and lets it go on. |

If the agent hits `max_steps`, `run_agent` raises a clear error that names the limit.

### 5.14 `aicookbook.evaluation` (A7, A8)

| Function | Returns | Job |
|---|---|---|
| `run_evaluation(cases, run_one_case)` | `{"match_rate": float, "results": list}` | Runs the app on each case (`{"input", "expected"}`) and returns how many answers matched. |
| `judge_answers(results, checks=("relevance",), deployment=None, api=None)` (A8) | `list[dict]` | Asks a model judge (our own `get_structured_answer()`) to score each answer from `run_evaluation()`: "relevance" (does it answer the question?), "correctness" (does it agree with the expected answer?) or "groundedness" (is it based on the case's "context"?). Each item: `{"input", "check", "score" (1.0 or 0.0), "explanation", "trace_id"}`. Each score is also saved on its trace in Phoenix. |

### 5.15 `aicookbook.prompts` (A8)

| Function | Returns | Job |
|---|---|---|
| `get_prompt(name, version=None, variables=None)` | `{"messages": list, "version": str}` | Loads a prompt from Phoenix by name (the newest version if `version` is None), fills in its `{{ variables }}`, and returns the messages, for example `[{"role": "system", "content": "..."}]`. |

### 5.16 `aicookbook.feedback` (A8)

| Function | Returns | Job |
|---|---|---|
| `record_feedback(trace_id, score, comment="")` | `None` | Saves a user's feedback (1 = good, 0 = bad) on a trace in Phoenix, with the name "user_feedback". |

### 5.17 `aicookbook.ml_models`: dropped

Dropped on 2026-12-17: the SDK is for AI apps only, not classic ML models. See ADR-009.

## 6. Settings (environment variables)

None of these are secrets, except `PHOENIX_API_KEY`. Keep it in the Keychain or Key Vault, never in a file.

| Variable | Example | Used by |
|---|---|---|
| `AICOOKBOOK_FOUNDRY_ENDPOINT` | `https://<resource>.services.ai.azure.com` | models, search, agents, evaluation judges |
| `AICOOKBOOK_CHAT_API` | `openai` (default) or `anthropic` | models, agents, judges |
| `AICOOKBOOK_CHAT_DEPLOYMENT` | `chat` | models, agents, judges |
| `AICOOKBOOK_EMBEDDING_DEPLOYMENT` | `embedding` | models, search |
| `AZURE_SEARCH_ENDPOINT` | `https://<name>.search.windows.net` | search |
| `AZURE_STORAGE_ACCOUNT_URL` | `https://<name>.blob.core.windows.net` | storage |
| `AICOOKBOOK_DOCUMENTS_ENDPOINT` | `https://<resource>.cognitiveservices.azure.com/` | documents |
| `AZURE_COSMOS_ENDPOINT` | `https://<name>.documents.azure.com:443/` | database, audit |
| `AICOOKBOOK_DATABASE_NAME` | `aicookbook` | database, audit |
| `AZURE_KEYVAULT_URL` | `https://<name>.vault.azure.net/` | secrets |
| `AZURE_LANGUAGE_ENDPOINT` | `https://<name>.cognitiveservices.azure.com/` | safety (PII) |
| `AZURE_CONTENT_SAFETY_ENDPOINT` | `https://<name>.cognitiveservices.azure.com/` | safety (content, prompt attacks) |
| `PHOENIX_COLLECTOR_ENDPOINT` | `http://localhost:6006` | tracing, prompts, feedback |
| `PHOENIX_API_KEY` | (secret) | tracing, prompts, feedback |
| `AICOOKBOOK_TIMEOUT_SECONDS` | `60` (default) | all network calls |
| `AICOOKBOOK_MAX_RETRIES` | `3` (default) | all network calls |

## 7. Errors

| Case | What the app sees |
|---|---|
| A setting is missing | `RuntimeError` that names each missing setting and gives an example value |
| An extra is not installed | `ImportError` with the exact command, for example `pip install "aicookbook[data]"` |
| A 429 or a timeout | Retried up to `AICOOKBOOK_MAX_RETRIES` times. Then the library's own error |
| Any other Azure or library error | The library's own error, unchanged, so its docs still help |
| An agent hits its step limit | `RuntimeError` that names the limit and how to raise it |

We use Python's built-in error types. No new error classes in v0.1.

## 8. Versioning

SemVer: `MAJOR.MINOR.PATCH`. The functions in section 5 are the contract.

| Change | Version change |
|---|---|
| Bug fix, no API change | `0.1.0` → `0.1.1` |
| New function, old code still works | `0.1.0` → `0.2.0` |
| Breaking change (rename, new return shape) | Before 1.0.0: minor version, with a note in `CHANGELOG.md`. After 1.0.0: major version |

1.0.0 comes when a real app uses the SDK and the API is stable.

## 9. Testing

| Kind | Needs Azure? | Where |
|---|---|---|
| Unit tests with fakes (a **fake** is an object that acts like the real client) | No | `tests/` |
| Real checks, run by hand on the user's own Azure | Yes | `integration_checks/` |
| Example scripts, one per module | Some | `examples/` |

Every setting error message has a unit test, because clear errors are a design goal.

## 10. Check at the start of each phase

These libraries change often. We check the current docs before we build.

| Phase | To check |
|---|---|
| A1 | Lowest Python version to support; `pyproject.toml` extras (done: section 11) |
| A2 (done: section 11) | Reasoning effort for each API style and each LangChain class; structured answers for each API style; embeddings on the v1 endpoint; that `<resource>.services.ai.azure.com` works for both endpoints on a real resource |
| A3 (done: section 11) | `azure-search-documents` hybrid query and filter syntax |
| A4 | Content Understanding or Document Intelligence: which one, and its Python library |
| A5 (done: section 11) | Cosmos DB free tier and partition keys; Key Vault roles |
| A6 (done: section 11) | PII and Content Safety libraries on Foundry; Phoenix span attributes for the trace ID |
| A7 | LangChain `create_agent` step limit (done: `ModelCallLimitMiddleware`, see section 11) |
| A8 | Human approval and memory in LangChain agents; Phoenix prompts, evals, annotations and cost API; Prompt Shields |

## 11. Library check results

### A1 (checked on PyPI, 2026-12-15)

| Library | Latest version | Python needed | What it means for us |
|---|---|---|---|
| azure-identity | 1.27.1 | ≥ 3.10 | `DefaultAzureCredential` works as planned. It also reads `AZURE_TOKEN_CREDENTIALS`, which lets a user narrow the sign-in chain (for example only `ManagedIdentityCredential` in Azure). No SDK code needed: we document it |
| openai | 3.69.1 | ≥ 3.10 | Core install |
| arize-phoenix-otel | 0.17.3 | 3.11 to 3.15 | Core install. Sets the lowest Python to 3.11 |
| openinference-instrumentation-openai | 0.1.80 | 3.10 to 3.15 | Core install |
| anthropic | 2.21.0 | ≥ 3.10 | Core install (Claude through `AnthropicFoundry`, added 2026-12-15) |
| openinference-instrumentation-anthropic | 3.4.2 | 3.10 to 3.15 | Core install (added 2026-12-15) |
| openinference-instrumentation-langchain | 0.1.93 | 3.10 to 3.14 | `[agents]` extra. **Python 3.15 not supported yet** |
| langchain / langgraph | 1.7.0 / 1.3.3 | ≥ 3.11 | `[agents]` extra |
| langchain-azure-ai | 1.4.3 | ≥ 3.11 | `[agents]` extra (added 2026-12-15). Brings `langchain-openai` and `langchain-anthropic` with it |
| azure-search-documents | 12.1.0 | ≥ 3.10 | `[data]` extra |
| azure-storage-blob | 12.31.1 | ≥ 3.10 | `[data]` extra |
| azure-cosmos | 4.17.1 | ≥ 3.9 | `[data]` extra |
| azure-keyvault-secrets | 4.12.0 | ≥ 3.10 | `[data]` extra |
| azure-ai-documentintelligence / azure-ai-contentunderstanding | 1.0.2 / 1.1.0 | ≥ 3.8 / ≥ 3.9 | `[data]` extra. Which one: A4 |
| azure-ai-textanalytics | 5.4.0 | ≥ 3.8 | `[safety]` extra (PII) |
| azure-ai-contentsafety | 1.0.0 | ≥ 3.7 | `[safety]` extra |
| arize-phoenix-client | 5.0.0 | 3.11 to 3.15 | `[llmops]` extra (arize-phoenix-evals was removed on 2026-12-17: our judges use `get_structured_answer()`) |
| pytest | 9.2.0 | ≥ 3.10 | `[test]` extra (for us only) |
| setuptools | 84.2.1 | ≥ 3.10 | Build tool, as in aikit |

**Decisions from this check**
- **Python: 3.11 to 3.14.** Phoenix and LangChain need 3.11 or newer. The LangChain tracer does not support 3.15 yet. The laptop has 3.14.10.
- **Build tool: setuptools**, the same as aikit.
- Version ranges in `pyproject.toml`: at least the version checked today, below the next major version (for example `openai>=3.69,<4`).

### A2 (checked 2026-12-15: Microsoft Learn, Claude docs, LangChain reference and source)

| Topic | What the docs say | What we do |
|---|---|---|
| OpenAI-compatible client | `OpenAI(base_url="https://<resource>.openai.azure.com/openai/v1/", api_key=token_provider)`. The token provider comes from `get_bearer_token_provider(credential, "https://ai.azure.com/.default")` and refreshes the token by itself. `services.ai.azure.com` is also accepted | `get_openai_client()` uses `<AICOOKBOOK_FOUNDRY_ENDPOINT>/openai/v1/` |
| Claude client | `AnthropicFoundry(base_url=... or resource=..., azure_ad_token_provider=token_provider)`. Same scope. `model` = deployment name | `get_anthropic_client()` uses `<AICOOKBOOK_FOUNDRY_ENDPOINT>/anthropic/` |
| Responses API vs Chat Completions | Some non-OpenAI models do not support the Responses API (`400 Model not supported`). Chat Completions works with more models | The LangChain OpenAI-style model uses Chat Completions (`use_responses_api=False`) |
| LangChain classes | `AzureAIOpenAIApiChatModel` extends `ChatOpenAI`; endpoint `.../openai/v1`. `AzureAIAnthropicChatModel` extends `ChatAnthropic`; endpoint = resource root (the class adds `/anthropic`). Both accept a `TokenCredential`, so we pass `get_credential()` | `get_chat_model()` builds one of the two |
| Reasoning effort | OpenAI style: `reasoning_effort` (Chat Completions). Anthropic style: `output_config={"effort": ...}`. The LangChain classes pass these on to their parent classes | Exact names are checked against the installed source before we code |
| Structured answers | Anthropic: `client.messages.parse(..., output_format=Shape)` returns `.parsed_output`. OpenAI style: `chat.completions.parse(response_format=Shape)`; the v1 page does not confirm it for non-OpenAI models | Code both; the real check tells us which models support it |
| Embeddings on v1 | Not listed on the v1 page. They worked on the v1 endpoint in aikit on real Azure (2026-12) | `make_embeddings()` uses `client.embeddings.create` |
| Retries | Both clients retry short-lived errors by themselves (default 2 times) and take `timeout` and `max_retries` | We set both from our settings (rule 3) |

**Checked in the installed source (2026-12-15):** `anthropic` 2.21.0, `openai` 3.69.1, `langchain-azure-ai` 1.4.3, `langchain-openai` 1.8.10, `langchain-anthropic` 1.9.1.

| Class | Parameters we use |
|---|---|
| `AnthropicFoundry` | `base_url`, `azure_ad_token_provider`, `timeout`, `max_retries` |
| `AzureAIOpenAIApiChatModel` (parent `ChatOpenAI`) | `endpoint`, `credential`, `model`, `max_retries`, `timeout`, `reasoning_effort`, `use_responses_api` |
| `AzureAIAnthropicChatModel` (parent `ChatAnthropic`) | `endpoint`, `credential`, `model`, `max_tokens`, `max_retries`, `timeout`, `reasoning_effort` (also called `effort`) |

- Both LangChain classes take the same argument name, `reasoning_effort`. So `get_chat_model()` needs no special case for it.
- `openai` has `chat.completions.parse`. `anthropic` has `messages.parse(output_format=...)`.

**Still unverified:** structured answers and reasoning effort on non-OpenAI models (real check).

### A3 (checked 2026-12-15: azure-search-documents 12.1.0 README and changelog; aikit code that worked on real Azure with 12.1)

| Topic | What we found | What we do |
|---|---|---|
| Sign-in | `SearchIndexClient` and `SearchClient` take a `TokenCredential` | Pass `get_credential()`. No admin key |
| Index fields | `SimpleField` (key, filters), `SearchableField` (text), `SearchField` with `vector_search_dimensions` and `vector_search_profile_name` (vectors). Vector search needs `VectorSearch` with an `HnswAlgorithmConfiguration` and a `VectorSearchProfile` | `create_index()` makes `id`, `source`, `content`, `content_vector`, plus one filterable text field for each name in `filter_fields` |
| Vector query | `VectorizedQuery(vector=..., k_nearest_neighbors=..., fields=...)`. 12.x renamed `k` to `k_nearest_neighbors` | Hybrid search: `search_text` plus one `VectorizedQuery` with `k_nearest_neighbors=50`, then `top` results |
| Filters | OData text, for example `category eq 'wildfire'` | `filters={"category": "wildfire"}` becomes that text. A `'` in a value is doubled (`''`), so a value cannot change the filter |
| Load | `upload_documents(documents=[...])` returns one result per document, with `.succeeded` and `.key` | Load in batches of 100 chunks. Any failed key gives one clear error |
| Document keys | Only letters, digits, `_`, `-` and `=` | Chunk ID = the source with other characters changed to `_`, then `-0`, `-1`, ... |
| Free tier | 1 Free service per subscription, 3 indexes, 50 MB | Enough for the checks. Semantic ranking is not used |
| Splitting text | No splitter in the library | Our own simple splitter: about 2,000 characters per chunk, 200 characters of overlap, cut at a paragraph or a space where possible |

**C1 (2026-12-18):** k = 50 does **not** put the wildfire document in the top 3 for "house near forest fires". It is at rank 5. See section 11.

### A4 (checked 2026-12-15: PyPI READMEs of azure-storage-blob 12.31.1, azure-ai-documentintelligence 1.0.2, azure-ai-contentunderstanding 1.1.0)

| Topic | Document Intelligence | Content Understanding |
|---|---|---|
| Library | `azure-ai-documentintelligence` 1.0.2 | `azure-ai-contentunderstanding` 1.1.0 |
| Resource | A Foundry (AI Services) resource, endpoint `https://<resource>.cognitiveservices.azure.com/` | A Foundry resource, endpoint `https://<resource>.services.ai.azure.com/` |
| Sign-in | `DefaultAzureCredential` | `DefaultAzureCredential` |
| Read text | `begin_analyze_document("prebuilt-layout", body=<bytes>)` → `result.content` | `begin_analyze(...)` with `prebuilt-documentSearch` → `result.contents[0].markdown` |
| Fields | `features=[DocumentAnalysisFeature.KEY_VALUE_PAIRS]` → `result.key_value_pairs` (for example "Age" → "24"). No language model needed | Prebuilt or custom analyzers. They **need** model deployments (gpt-4.1 or gpt-4.1-mini, plus text-embedding-3-large) and a one-time "default models" setup step |
| Cost | Price per page | Price per page **plus** the model tokens |

Blob Storage: `BlobServiceClient(account_url, credential)`; `get_blob_client(container, blob).upload_blob(data, overwrite=True)` and `.download_blob().readall()`. Role: Storage Blob Data Contributor.

**Choice:** Document Intelligence, `prebuilt-layout` with key-value pairs (ADR-012).

Confirmed from the installed source (azure-ai-documentintelligence 1.0.2, azure-storage-blob 12.31.1):

| Class or function | Parameters we use |
|---|---|
| `DocumentIntelligenceClient` | `endpoint`, `credential` (TokenCredential) |
| `begin_analyze_document` | `model_id`, `body` (file bytes), `features` |
| `DocumentAnalysisFeature.KEY_VALUE_PAIRS` | value `"keyValuePairs"` |
| `DocumentKeyValuePair` | `key`, `value` (can be empty), `confidence`; each element has `.content` |
| `BlobServiceClient` | `account_url`, `credential` (TokenCredential) |

### A5 (checked 2026-12-16: azure-cosmos 4.17.1 and azure-keyvault-secrets 4.12.0, README and installed source)

| Topic | What we found | What we do |
|---|---|---|
| Cosmos sign-in | `CosmosClient(url, credential)` takes a `TokenCredential`. Entra ID uses Cosmos DB's **own** data roles, for example "Cosmos DB Built-in Data Contributor", given with `az cosmosdb sql role assignment create`, not the normal Azure roles | Pass `get_credential()`. The C1 Bicep gives the data role |
| Create database and containers | With Entra ID, the data plane cannot create databases or containers. That is a control-plane job | The SDK does not create them. The C1 Bicep creates the database and containers |
| Partition key | Each container has a partition key path, chosen when it is made. `read_item(item, partition_key)` needs the record's partition key value | `get_record(container, record_id, partition_key=None)`: `None` means the partition key is the `id` (path `/id`, our default in Bicep) |
| Save | `upsert_item(body)` creates or replaces | `save_record()` uses it. The record must have a text `id` |
| Not found | `read_item` raises `CosmosResourceNotFoundError` | `get_record()` returns `None` |
| Query | `query_items(query, parameters=[{"name": "@x", "value": ...}], enable_cross_partition_query=True)` | `find_records()` uses parameters for every value. Field names cannot be parameters, so we check them (letters, digits, `_`) |
| System fields | Cosmos adds `_rid`, `_self`, `_etag`, `_attachments`, `_ts` to each record | The SDK removes them, so a record comes back the same as it was saved |
| Key Vault | `SecretClient(vault_url, credential).get_secret(name).value`. Role: "Key Vault Secrets User". A missing secret raises `ResourceNotFoundError` | `get_secret()` gives a clear error with the secret **name**, never the value |

**Still unverified (C1):** the Cosmos data role, and the free tier (1 account per subscription).

### A6 (checked 2026-12-16: arize-phoenix-otel 0.17.3 installed source; PyPI READMEs of azure-ai-textanalytics 5.4.0 and azure-ai-contentsafety 1.0.0)

| Topic | What we found | What we do |
|---|---|---|
| Phoenix connect | `register(project_name, batch, auto_instrument, ...)`. It reads `PHOENIX_COLLECTOR_ENDPOINT` and `PHOENIX_API_KEY` from the environment. Passing the endpoint as an argument sends gRPC to the wrong port (aikit, 2026-12-10) | `setup_tracing()` checks that `PHOENIX_COLLECTOR_ENDPOINT` is set, then calls `register(project_name=app_name, batch=True, auto_instrument=True)` without the endpoint |
| Auto-tracing | `auto_instrument=True` turns on every installed OpenInference tracer. Installed now: `openai`, `anthropic`, `langchain` | No extra code per provider |
| Trace ID | OpenTelemetry has a trace ID only **inside** a span. Auto-tracing makes a span only around each model call, so between calls there is no trace ID | New: `trace_request(name)`, used as `with trace_request("answer-question"):`. All model calls inside it join **one** trace, and `get_trace_id()` works inside it. The span also gets the request ID from `logs.py` |
| PII | `TextAnalyticsClient(endpoint, credential).recognize_pii_entities([text])`. Each entity has `text`, `category`, `offset`, `length`. Its own `redacted_text` uses `*****`, not labels. Role: "Cognitive Services Language Reader" (or "Cognitive Services User") | `mask_pii()` builds the labels itself from `offset` and `length`, from the end of the text to the start. `Person` → `[NAME]`. Other categories → the name in capitals with `_` between words: `Address` → `[ADDRESS]`, `PhoneNumber` → `[PHONE_NUMBER]`. Overlapping entities are joined, so every character is masked |
| PII in logs | The README warns that the library's DEBUG logs hold the unmasked text, but only when `logging_enable=True` is set on the client | We never set `logging_enable` |
| PII offsets | Installed 5.4.0: `recognize_pii_entities(documents, *, string_index_type=...)`. The Python library counts by Unicode code point, the same as a Python string index | `mask_pii()` uses `text[offset:offset + length]` directly, with no conversion |
| Content Safety version | `langchain-azure-ai` 1.4.3 needs `azure-ai-contentsafety>=1.1.0b1` (a beta). So the venv has 1.1.0b1, not the stable 1.0.0. `analyze_text(options)` is the same in both | Our code works with both. In A8.2 the pin became `>=1.1.0b1,<2` (Prompt Shields needs the beta) |
| Harmful content | `ContentSafetyClient(endpoint, credential).analyze_text(AnalyzeTextOptions(text=...))` → `categories_analysis`: each item has `category` (Hate, SelfHarm, Sexual, Violence) and `severity` 0, 2, 4 or 6. Role: "Cognitive Services User" | `check_content(text, block_at_severity=4)`: not allowed if any category has severity 4 or more (the same level as Foundry's default filter) |
| Audit | No library needed: Cosmos DB (A5). `create_item` fails if the ID exists; `upsert_item` would replace | `write_audit_record()` uses `create_item` with a new random ID, so a record is never changed. Container `audit-records`, partition key `/id`. No request started → `request_id` is `None` (not the log's `"-"`) |

**C1 (2026-12-18):** Language and Content Safety work on the Foundry resource with Entra ID. Phoenix shows the OpenAI and the Claude model calls with their tokens.

### A7 (checked 2026-12-17: installed source of langchain 1.7.0, langgraph 1.3.3, langchain-core 1.9.5; a real agent run with a fake model)

| Topic | What we found | What we do |
|---|---|---|
| Build an agent | `langchain.agents.create_agent(model, tools, *, system_prompt, middleware, checkpointer, ...)` returns a LangGraph graph. `agent.invoke({"messages": [...]})` returns `{"messages": [...]}` | `build_agent()` calls `create_agent()`. `run_agent()` calls `invoke()` |
| Step limit | LangGraph's own limit (`recursion_limit`) is now 10,007 graph steps by default, so it does not stop a looping agent in practice. LangChain has `ModelCallLimitMiddleware(run_limit=N, exit_behavior="error")`: it raises `ModelCallLimitExceededError` before model call N+1 (tested: limit 2 stops a looping agent after 2 calls) | One step = one model call. `build_agent(max_steps=10)` adds this middleware. `run_agent()` turns the error into a `RuntimeError` that names the limit and how to raise it. We do not use `recursion_limit` |
| The answer text | The last message is an `AIMessage`. Its `content` can be text (OpenAI style) or a list of blocks (Claude). `.text` gives the plain text for both (tested) | `run_agent()` returns `messages[-1].text` |
| Tracing | The LangChain tracer (installed with `[agents]`) traces each model and tool step, with no extra code | Nothing to add |
| Test fake | `FakeMessagesListChatModel(responses=[...])` from `langchain_core` returns the given messages in order. It needs a `bind_tools()` that returns itself | The tests use it, so they run the real `create_agent()` graph with no network |
| Scope | Memory per conversation (`conversation_id`, a checkpointer) and human approval are A8 | A7 builds `build_agent(chat_model, tools, system_prompt, max_steps=10)` and `run_agent(agent, message)`. A8 adds `conversation_id`, `tools_needing_approval` and `resume_agent()` |
| Evaluation match | A match rule is needed for `run_evaluation()` | Text answers: equal after removing spaces at the ends, and ignoring capitals and extra spaces inside ("  Leeds " = "leeds"). Other answers (numbers, dicts): plain `==`. A case that raises an error counts as not matched, and the run goes on. Each case runs in its own `trace_request()`, so each result has its trace ID (A8 feedback and judges use it) |

### A8.1 (checked 2026-12-17: installed source of langchain 1.7.0 and langgraph 1.3.3; a real agent run with a fake model)

| Topic | What we found | What we do |
|---|---|---|
| Memory | `create_agent(..., checkpointer=InMemorySaver())`. Each call passes `{"configurable": {"thread_id": ...}}`. Messages with the same thread ID are kept; another thread ID starts empty (tested: 10 messages after 3 turns; a new thread had 0) | `build_agent()` always adds an `InMemorySaver`. `run_agent(agent, message, conversation_id=None)` uses the conversation ID as the thread ID. No ID → a new random one. The result always has `conversation_id`, so the app can send the next message to the same conversation |
| Memory limit | `InMemorySaver` keeps the memory in the app's own memory only. It is lost when the app stops, and two app copies do not share it | Fine for this SDK and its examples. A shared store (for example Postgres or Cosmos DB) is not in 0.1.0. The README says so |
| Approval | `HumanInTheLoopMiddleware(interrupt_on={"tool_name": {"allowed_decisions": ["approve", "reject"]}})`. Before the tool runs, the agent pauses. `invoke(..., version="v2")` returns a `GraphOutput` with `.value` (the state) and `.interrupts`. Each interrupt value has `action_requests`: `[{"name", "args", "description"}]` | `build_agent(..., tools_needing_approval=["book_repair"])` adds this middleware with approve and reject only. A name that is not one of the tools gives a clear error. `run_agent()` returns `{"status": "waiting_for_approval", "conversation_id", "tool_calls": [{"name", "args"}]}` |
| Resume | `invoke(Command(resume={"decisions": [...]}), config, version="v2")`. One decision for each action request, in order: `{"type": "approve"}` or `{"type": "reject", "message": reason}`. On reject, the tool does not run; the model gets "User rejected the tool call ... with reason: ..." and answers (tested). LangChain adds "Do not retry this tool call unless the user explicitly requests it." only when no reason is given. **C1 (2026-12-18):** with only a reason, GPT asked for the same tool call again. Fix: the SDK adds those words after the reason (`DO_NOT_RETRY`), and sends no message when there is no reason | `resume_agent(agent, conversation_id, approved, reason="")` gives the same decision to every waiting tool call. Nothing waiting → a clear error. It returns the same shape as `run_agent()` |
| Tool call IDs | The fake model must give each tool call its own ID. With the same ID twice, the second call was not paused | Tests give each fake tool call its own ID. Real models always do |
| Step limit and resume | `run_limit` counts model calls in **one run**, and each `invoke()` is a new run, including a resume (tested: 6 resumes, no limit error) | `max_steps` = the most model calls for one message or one resume. A tool that needs approval cannot loop without a person, so this is safe. The docstring says so |

### A8.2 (checked 2026-12-17: azure-ai-contentsafety CHANGELOG on GitHub; installed source of 1.1.0b1)

| Topic | What we found | What we do |
|---|---|---|
| Which version | Prompt Shields came in **1.1.0b1** (2026-09-14, a beta): "Added support for prompt shielding". The stable **1.0.0** (2023-12-15) does not have it. There is no newer stable version | We need 1.1.0b1 (see "Pin" below) |
| The call | `ContentSafetyClient.shield_prompt(ShieldPromptOptions(user_prompt=..., documents=[...]))` → `ShieldPromptResult`: `user_prompt_analysis.attack_detected` (True/False) and `documents_analysis[i].attack_detected`, one for each document. Path `/text:shieldPrompt`. Role: "Cognitive Services User". Its own client, with the library's preview API version | `check_prompt_attack(text, documents=None)` → `{"attack_found": bool, "in_message": bool, "in_documents": [bool, ...]}`. `attack_found` is True if the message or any document has an attack |
| Two kinds of attack | The user message is checked for jailbreak attempts ("ignore your rules"). Documents (for example search results or an uploaded file) are checked for hidden instructions to the model | Check the message before the model sees it. Check search results before they go into the prompt |
| API version | 1.1.0b1 uses the service API version `2026-09-01-preview` for **every** call, also for `analyze_text()` (A6 `check_content()`). 1.0.0 uses a stable version | **C1 (2026-12-18):** Prompt Shields works with the preview version. `analyze_text()` fails with `UnsupportedApiVersion`. Fix: `check_content()` has its own client with `TEXT_ANALYSIS_API_VERSION = "2023-10-01"` (checked on real Azure first) |
| Pin | `[safety]` now says `azure-ai-contentsafety>=1.0,<2`. pip does not pick a beta unless the pin names one, so a user with only `[safety]` gets 1.0.0, which has no `shield_prompt` | **Done (user approved, 2026-12-17):** the pin is now `>=1.1.0b1,<2`. `langchain-azure-ai` (in `[agents]`) already needed this beta, so nothing new was downloaded |

### A8.3 (checked 2026-12-17: PyPI READMEs of arize-phoenix-client 5.0.0 and arize-phoenix-evals 5.1.0; Phoenix docs. The evals README is partly out of date)

| Topic | What we found in the docs | To confirm in the installed source |
|---|---|---|
| Versions | Client 5.0.0 (2026-12-11) and evals 5.1.0 (2026-12-16). Both need Python 3.11 to 3.15. Our pins `>=5.0,<6` fit | — |
| Client | `from phoenix.client import Client`; `Client()` reads `PHOENIX_ENDPOINT`, and if that is not set, it uses `PHOENIX_COLLECTOR_ENDPOINT`. `PHOENIX_API_KEY` for sign-in. So our one setting `PHOENIX_COLLECTOR_ENDPOINT` is enough | That `Client()` with no arguments really falls back to `PHOENIX_COLLECTOR_ENDPOINT` |
| Prompts | `client.prompts.get(prompt_identifier=name, tag=...)`; `prompt.format(variables={...})` gives the arguments for `chat.completions.create(**...)`. Create: `client.prompts.create(name=..., version=PromptVersion([messages], model_name=...))`. Variables use `{{ name }}` | How to get a version by its ID; the names of the template text and version ID fields; whether `format()` also works for Claude |
| Feedback | `client.spans.add_span_annotation(span_id=..., annotation_name=..., annotator_kind="HUMAN", label=..., score=..., explanation=...)` | Whether there is a method for a **trace** (we keep trace IDs, not span IDs) |
| Cost | No cost page and no cost method for one trace in the docs. Sessions have `total_cost`. `client.spans.get_spans(...)` and `get_spans_dataframe(...)` exist | Where tokens and cost are on a span; how Phoenix gets the price for an Azure deployment name |
| Judges | `from phoenix.evals.llm import LLM`; `LLM(provider="openai", model=...)` (also "anthropic"). Built-in judges in `phoenix.evals.metrics`: `FaithfulnessEvaluator` (groundedness: input, context, output), `CorrectnessEvaluator`, `RetrievalRelevanceEvaluator`. `evaluator.evaluate({...})` → a list of `Score` (name, score, label, explanation, kind, direction) | Whether `LLM` accepts our own `openai.OpenAI` client (Foundry endpoint and Entra ID token) or Anthropic client; the input fields of each judge |

**Checked in the installed source (2026-12-17, after the `[llmops]` install: 8 new packages, no upgrades):**

| Topic | What the source shows | What we do |
|---|---|---|
| Feedback on a trace | `client.traces.add_trace_annotation(trace_id=, annotation_name=, annotator_kind="HUMAN", label=, score=, explanation=, metadata=, sync=False)`. Phoenix trace IDs are 32 hex characters, the same as `get_trace_id()` | `record_feedback(trace_id, score, comment="")` uses it, with the name "user_feedback" |
| Prompts | `client.prompts.get(prompt_identifier=, prompt_version_id=, tag=)` returns a `PromptVersion`. A missing prompt gives `ValueError("Prompt not found: ...")`: the client turns the 404 into it itself (**C1, 2026-12-18**: the first fake gave an HTTP 404 error, so the SDK's own message never showed) | `get_prompt(name, version=None)`: `version` is the Phoenix version ID. A missing prompt gives a clear `RuntimeError`. Other errors (for example 401) keep their own message |
| Tokens | `client.spans.get_spans(project_identifier=, trace_ids=[...])` returns the spans of one trace. Each model call span has `attributes["llm.model_name"]`, `["llm.token_count.prompt"]` and `["llm.token_count.completion"]` (OpenInference names) | `get_trace_cost()` adds up the tokens of every model call span in the trace. It needs the project name: `setup_tracing(app_name)` keeps it |
| Cost | The client has **no** cost field for a trace or a span. Cost attribute names exist (`llm.cost.total`) but the tracers do not set them. Phoenix's own cost table is not in this client | Decision needed (see below) |
| Judge model | `LLM(provider=, model=, client=, sync_client_kwargs=, async_client_kwargs=)`. For "openai" it makes `OpenAI(**kwargs)` **and** `AsyncOpenAI(**kwargs)`. For "anthropic" it makes plain `Anthropic(**kwargs)`, not `AnthropicFoundry`, so it cannot refresh an Entra ID token for Claude | Decision needed (see below) |
| Built-in judges | `phoenix.evals.metrics`: 16 judges, for example `FaithfulnessEvaluator`, `CorrectnessEvaluator`, `HallucinationEvaluator`, `DocumentRelevanceEvaluator`. Each takes `llm=` an `LLM` | Depends on the judge model decision |

**Decisions (user approved, 2026-12-17):**

| Decision | What | Why |
|---|---|---|
| Judges | `judge_answers()` uses our own `get_structured_answer()` with a short judge instruction for each check, not Phoenix's `LLM` | It works for every Foundry provider with Entra ID and refreshes the token. Phoenix's `LLM` cannot refresh a token for Claude. The price: our 3 judge instructions are less tested than Phoenix's |
| Judge result | The judge answers `{"explanation": str, "passed": bool}`, explanation first, so the model gives its reason before its verdict. Score = 1.0 if passed, else 0.0. The score is saved on the case's trace with `add_trace_annotation(annotator_kind="LLM", annotation_name=<check>)`, only when the case has a trace ID | A trace ID exists only when tracing is set up |
| Groundedness | Needs the sources. `run_evaluation()` copies an optional `"context"` from each case into its result. Groundedness on a result with no context gives a clear error | — |
| Cost | `get_trace_cost(trace_id, prices)`: the caller gives the prices per million tokens for each model name. The SDK never guesses a price | Phoenix's client gives tokens but no cost |
| Project name | `setup_tracing(app_name)` keeps `app_name`. `get_trace_cost()` uses it as the Phoenix project. Not set up → clear error | `get_spans()` needs the project |
| Phoenix client | One internal module, `aicookbook/phoenix_client.py`, makes the `phoenix.client.Client` once and reuses it. It checks `PHOENIX_COLLECTOR_ENDPOINT` first for a clear error; `Client()` then reads it and `PHOENIX_API_KEY` itself | prompts, feedback, cost and judges all need it |
| Prompts | `prompt.format(variables=..., sdk="openai")` gives plain chat messages for a prompt saved for any provider (tested with an Anthropic prompt) | One shape for every provider |
| `arize-phoenix-evals` | Not used. Removed from `[llmops]` with the user's OK (2026-12-17) | — |

### C1: real checks on Azure (2026-12-18)

The 7 scripts in `integration_checks/` ran on one subscription. The resources were created, checked and deleted on the same day.

| Check | Result | What we found |
|---|---|---|
| 1 Models | 11 of 11 | An OpenAI-compatible chat model, a Claude model and an embedding model all work with Entra ID |
| 2 Search | 6 of 7 | Hybrid search puts the wildfire guide at rank 5 for "house near forest fires", not in the top 3. Why: the index has only 10 documents, so vector k = 50 gives every document. RRF (Reciprocal Rank Fusion, which joins the two ranked lists) then ranks documents with a keyword match above a document that matches only by meaning. Kept as is |
| 3 Files and documents | 4 of 4 | — |
| 4 Database and secrets | 8 of 8 | The Cosmos DB data role from the Bicep works |
| 5 Tracing, safety and audit | 7 of 8 | Fix: `check_content()` now uses the stable API version `2023-10-01` (section A8.2). Kept fail: a clear violent threat got Violence 0. The raw JSON from Azure shows 0, on two resources and with both API versions. This is the service, not the SDK |
| 6 Agents | 10 of 10 | Fix: "do not retry" after a rejected tool call (section A8.1) |
| 7 Evaluation and LLMOps | 12 of 12 | Fix: the missing-prompt error (section A8.3). The judge gave all 30 scores. The token counts in Phoenix match the model replies |
| **Total** | **58 of 60** | 3 SDK bugs fixed. The 2 fails are kept on purpose: the tests were not changed to pass |

**What we learned about the deploy:**

| Finding | What to do |
|---|---|
| Azure can block new model deployments with error 715-123420 ("unusual activity"). It also happened in the portal | Deploy with `deployModels=false` and use an existing Foundry resource for the models. The model settings are separate from the other endpoints, so this works |
| AI Search can have no capacity in a region (`InsufficientResourcesAvailable`) | Set `searchLocation` to another region |
| Azure changes the letter case of Bicep output names, for example `aicookbooK_CHAT_DEPLOYMENT` | Change the names to upper case before you export them |

**Still unverified:** the Claude deployment in the Bicep (`deployClaude`). It was never deployed.
