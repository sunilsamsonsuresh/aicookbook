# aicookbook

A Python SDK for building agentic AI apps on Azure.

- **No API keys.** Sign-in goes through Entra ID (`DefaultAzureCredential`). You bring your own Azure.
- **Traced.** Every model call, search and agent step shows in Phoenix.
- **Any model in Microsoft Foundry.** OpenAI, Anthropic Claude, DeepSeek, Llama, Mistral, Grok and others.
- **Thin.** Functions give you the normal library clients, so their docs still apply.

**Status:** version 0.1.0, [on PyPI](https://pypi.org/project/aicookbook/). Every module was checked on real Azure: 58 of 60 checks pass. The 2 known gaps are in [CHANGELOG.md](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/CHANGELOG.md).

## Install

Python 3.11 to 3.14.

```bash
pip install aicookbook
```

The base install has models, tracing and evaluation. Add extras for the other parts:

| Extra | Adds | Install |
|---|---|---|
| `data` | Search, storage, documents, database, secrets, audit | `pip install "aicookbook[data]"` |
| `safety` | Personal data masking, harmful content, prompt attacks | `pip install "aicookbook[safety]"` |
| `agents` | LangChain chat models and agents on LangGraph | `pip install "aicookbook[agents]"` |
| `llmops` | Phoenix prompts, feedback, trace cost, saved judge scores | `pip install "aicookbook[llmops]"` |
| `all` | All of the above | `pip install "aicookbook[all]"` |

## Before you start

1. Sign in to Azure: `az login`. aicookbook uses `DefaultAzureCredential`, so it needs no API keys.
2. Give your identity the **Foundry User** role on your Foundry resource.
3. Set the settings as environment variables. These two are enough to call a model:

```bash
export AICOOKBOOK_FOUNDRY_ENDPOINT="https://<resource>.services.ai.azure.com"
export AICOOKBOOK_CHAT_DEPLOYMENT="<your chat deployment name>"
```

The full list of settings is in [docs/design-note.md](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/docs/design-note.md), section 6.

## Quick start

Ask a model one question and get a typed answer back:

```python
from pydantic import BaseModel

from aicookbook.azure.models import get_structured_answer
from aicookbook.settings import check_settings


# The shape of the answer we want.
class CityAnswer(BaseModel):
    city: str
    country: str


# Fail at once, with one clear message, if a setting is missing.
check_settings(["AICOOKBOOK_FOUNDRY_ENDPOINT", "AICOOKBOOK_CHAT_DEPLOYMENT"])

answer = get_structured_answer("Which city is the Eiffel Tower in?", CityAnswer)
print(answer.city, "/", answer.country)
```

For a Claude deployment, add `deployment="<your Claude deployment>", api="anthropic"`.
More examples, one for each module, are in [examples/](https://github.com/sunilsamsonsuresh/aicookbook/tree/main/examples).

## Start here: what is in this repo

Read and use the files in this order.

### 1. Design

| Path | What it is | Status |
|---|---|---|
| [docs/problem-statement.md](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/docs/problem-statement.md) | Why aicookbook exists | Done |
| [docs/design-note.md](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/docs/design-note.md) | Every public function, its settings and its errors | Done |
| [docs/decisions/](https://github.com/sunilsamsonsuresh/aicookbook/tree/main/docs/decisions) | ADR-001 to ADR-012: why we chose each design | Done |

### 2. The package: `src/aicookbook/`

| Module | Job | Service | Status |
|---|---|---|---|
| [settings.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/settings.py) | Check all settings at the start, with one clear error list | none | Done |
| [logs.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/logs.py) | Logs with a request ID | none | Done |
| [azure/identity.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/azure/identity.py) | One shared Azure sign-in for the whole app | Entra ID | Done |
| [azure/models.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/azure/models.py) | Models from any provider: OpenAI-compatible and Claude clients, chat model, structured answers, embeddings | Microsoft Foundry | Done (real check pending) |
| [azure/search.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/azure/search.py) | Create an index, load documents, hybrid search | Azure AI Search | Done (checked on Azure) |
| [azure/storage.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/azure/storage.py) | Store and read files | Blob Storage | Done (checked on Azure) |
| [azure/documents.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/azure/documents.py) | Read text and fields from a PDF | Foundry document tool | Done (checked on Azure) |
| [azure/database.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/azure/database.py) | Save, load and find JSON records | Cosmos DB | Done (checked on Azure) |
| [azure/secrets.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/azure/secrets.py) | Read a secret | Key Vault | Done (checked on Azure) |
| [tracing.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/tracing.py) | Send traces to Phoenix: one trace for each request, with its tokens and cost | Phoenix | Done (checked on Azure) |
| [azure/safety.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/azure/safety.py) | Hide personal data, block harmful text and find prompt attacks. Prompt attacks need `azure-ai-contentsafety` 1.1.0b1, a beta. `check_content()` can miss a threat: in a real check, Azure scored a clear threat as Violence 0. Keep the Foundry content filter on as well | Azure Language, Content Safety | Done (checked on Azure) |
| [azure/audit.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/azure/audit.py) | Record who or what decided, and why | Cosmos DB | Done (checked on Azure) |
| [agents.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/agents.py) | Agent with tools, a step limit, memory and human approval. The memory is kept inside the running app only: it is lost when the app stops | LangGraph | Done (checked on Azure) |
| [evaluation.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/evaluation.py) | Run test cases, measure the match rate, and score answers with a model judge (relevance, correctness, groundedness) | Phoenix + Foundry | Done (checked on Azure) |
| [prompts.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/prompts.py) | Load prompts by name and version, and fill in their variables. Needs `[llmops]` | Phoenix | Done (checked on Azure) |
| [feedback.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/src/aicookbook/feedback.py) | Save a user's thumbs up or down on the trace of the request. Needs `[llmops]` | Phoenix | Done (checked on Azure) |

### 3. Checks and examples

| Path | What it is | Status |
|---|---|---|
| [tests/](https://github.com/sunilsamsonsuresh/aicookbook/tree/main/tests) | Fast tests with fake services. No Azure, no network (`python -m pytest`) | Done |
| `integration_checks/` | Optional real checks on your own Azure. Run by hand after the deploy, in this order: [check1_models.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/integration_checks/check1_models.py), [check2_search.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/integration_checks/check2_search.py), [check3_files_and_documents.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/integration_checks/check3_files_and_documents.py), [check4_database_and_secrets.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/integration_checks/check4_database_and_secrets.py), [check5_tracing_safety_and_audit.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/integration_checks/check5_tracing_safety_and_audit.py), [check6_agents.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/integration_checks/check6_agents.py), [check7_evaluation_and_llmops.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/integration_checks/check7_evaluation_and_llmops.py). Run each with `python integration_checks/<name>.py`. [check_report.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/integration_checks/check_report.py) is shared: it runs each check and prints PASS or FAIL | Done (run on Azure 2026-12-18: 58 of 60 pass, see the design note, section 11) |
| [integration_checks/azure_resources/](https://github.com/sunilsamsonsuresh/aicookbook/tree/main/integration_checks/azure_resources) | Bicep to create the test resources. Commands in its README | Done (deployed and deleted 2026-12-18; the model deployments were blocked by Azure, see the design note, section 11) |
| [integration_checks/sample_data/](https://github.com/sunilsamsonsuresh/aicookbook/tree/main/integration_checks/sample_data) | Fake data for the checks: `home_safety_guides.json` (10 short guides) and `repair_request_form.pdf` (a one-page form) | Done |
| `examples/` | One small script per module. Done: [use_models.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/examples/use_models.py) (`python examples/use_models.py`), [use_search.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/examples/use_search.py) (`python examples/use_search.py`), [use_files_and_documents.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/examples/use_files_and_documents.py) (`python examples/use_files_and_documents.py form.pdf`), [use_database_and_secrets.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/examples/use_database_and_secrets.py) (`python examples/use_database_and_secrets.py`), [use_tracing_safety_and_audit.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/examples/use_tracing_safety_and_audit.py) (`python examples/use_tracing_safety_and_audit.py`), [use_agents_and_evaluation.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/examples/use_agents_and_evaluation.py) (`python examples/use_agents_and_evaluation.py`), [use_agent_memory_and_approval.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/examples/use_agent_memory_and_approval.py) (`python examples/use_agent_memory_and_approval.py`), [use_prompt_attack_check.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/examples/use_prompt_attack_check.py) (`python examples/use_prompt_attack_check.py`), [use_prompts_feedback_and_cost.py](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/examples/use_prompts_feedback_and_cost.py) (`python examples/use_prompts_feedback_and_cost.py`) | Done (checked against the code; not run on Azure) |

### 4. Package files

| Path | What it is | Status |
|---|---|---|
| [pyproject.toml](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/pyproject.toml) | Package name, version and the libraries it needs | Done |
| [CHANGELOG.md](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/CHANGELOG.md) | What changed in each version | Done |
| [LICENSE](https://github.com/sunilsamsonsuresh/aicookbook/blob/main/LICENSE) | The MIT license | Done |

## For developers: run the tests

First time only: make the virtual environment and install the SDK with its test tools.

```bash
cd aicookbook-sdk
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[test]"
```

`-e` (editable) means Python uses the code in `src/` directly, so a code change needs no new install.

Then run the tests. They need no Azure and no network:

```bash
.venv/bin/python -m pytest -v
```
