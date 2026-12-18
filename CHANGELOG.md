# Changelog

This file lists what changed in each version of aicookbook.
The newest version is at the top.
Version numbers follow [Semantic Versioning](https://semver.org): MAJOR.MINOR.PATCH.
Before 1.0.0, a MINOR version (for example 0.2.0) can contain breaking changes.

## 0.1.0 (not released yet)

The first release.

### Added

**Always installed** (`pip install aicookbook`):

| Module | Functions |
|---|---|
| `aicookbook.settings` | `check_settings` |
| `aicookbook.logs` | `setup_logging`, `start_request` |
| `aicookbook.azure.identity` | `get_credential` |
| `aicookbook.azure.models` | `get_openai_client`, `get_anthropic_client`, `get_chat_model`, `get_structured_answer`, `make_embeddings` |
| `aicookbook.tracing` | `setup_tracing`, `trace_request`, `get_trace_id`, `get_trace_cost` (`get_trace_cost` needs `llmops`) |
| `aicookbook.evaluation` | `run_evaluation`, `judge_answers` (saving the scores in Phoenix needs `llmops`) |

**Extras** (install with square brackets, for example `pip install "aicookbook[agents]"`):

| Extra | Module | Functions |
|---|---|---|
| `data` | `aicookbook.azure.search` | `create_index`, `load_documents`, `search` |
| `data` | `aicookbook.azure.storage` | `upload_file`, `download_file` |
| `data` | `aicookbook.azure.documents` | `read_document` |
| `data` | `aicookbook.azure.database` | `save_record`, `get_record`, `find_records` |
| `data` | `aicookbook.azure.secrets` | `get_secret` |
| `data` | `aicookbook.azure.audit` | `write_audit_record` |
| `safety` | `aicookbook.azure.safety` | `mask_pii`, `check_content`, `check_prompt_attack` |
| `agents` | `aicookbook.agents` | `build_agent`, `run_agent`, `resume_agent` |
| `llmops` | `aicookbook.prompts` | `get_prompt` |
| `llmops` | `aicookbook.feedback` | `record_feedback` |
| `all` | All of the above | — |

### Known limitations

- `check_prompt_attack` needs `azure-ai-contentsafety` 1.1.0b1, a beta version.
- `check_content` can miss a threat. In a real check, Azure scored a clear threat as Violence 0. Keep the Foundry content filter on as well.
- Agent memory is kept inside the running app only. It is lost when the app stops.
- In a very small search index (about 10 documents), hybrid search can rank a keyword match above a better match by meaning.
