# Problem statement: aicookbook

**Status:** Draft for v0.1.0
**Related:** [Design note](design-note.md), [Decisions](decisions/)

## 1. Summary

Developers who build agentic AI apps on Azure write the same plumbing again and again: sign-in, model calls, search, tracing, evaluation and safety checks. Each app does it in its own way. Many apps keep API keys in code, record nothing about what the AI did, and have no way to measure answer quality.

We will build **aicookbook**, a public Python SDK (software development kit: a library that other projects install and call). It gives an app one secure, traced and tested way to use Azure AI services. The app keeps its own business logic. aicookbook does the plumbing.

**Agentic AI app:** an app where the model picks tools and takes steps to finish a task. For example, an agent searches documents, reads a PDF and drafts an answer.

## 2. Users

| Who | What they need from aicookbook |
|---|---|
| App developer | Build an agentic app on Azure fast, with no keys and with tracing from the first line |
| Person who runs the app (operations) | See every step, its time, its tokens and its cost. Find why an answer was wrong |
| Reviewer (security or risk) | Proof that no keys are used, personal data is hidden, and every decision is recorded |
| Data scientist | Track training runs and load a trained model in the app, with a version |

## 3. Pain points

These come from real measurements in an earlier, smaller SDK (aikit 0.1.0) and its app.

### P1: Keys and too many sign-ins

- API keys in code can leak through git history, logs or screenshots. A key does not show *who* made a call.
- aikit made a new credential for each client: **11 sign-ins for one request**. Each sign-in costs time.

### P1: No view into what the AI did

**Tracing** means recording each step: the prompt, the answer, the tools the agent called, and the time each step took.

- Without traces, nobody can answer "why did the agent give this answer?".
- Without token counts, nobody knows the cost of one request.

### P1: Slow requests

- One request in the aikit app took **33 to 37 s**: 3 model calls, one after another, about 10 s each.
- **1,088 of 1,269** answer tokens were hidden reasoning tokens. Reasoning effort "low" cut one call from 4.7 s to 3.2 s. aikit had no setting for it.

### P2: One model provider only

- aikit could call only OpenAI models. Microsoft Foundry also has Claude, DeepSeek, Llama, Mistral, Grok and others, and Claude needs a different API (the Anthropic Messages API).
- An app could not try a model from another provider without new code.

### P2: Search misses relevant documents

- The query "house near forest fires" did not find the wildfire document in the top 3.
- aikit asked the vector search for only 3 results (k = 3). Microsoft suggests k = 30 to 50 for hybrid search.

### P2: Agents with no limits and no human step

- By default, an agent stops only after **9,999 steps**. A loop can run up a large bill.
- An agent cannot pause for a person to approve a step, then go on.

### P2: No LLMOps

**LLMOps:** the work to run language-model apps well over time.

- Prompts live inside the code. A prompt change needs a code release, and nobody knows which prompt version gave an answer.
- No test sets, no model judges and no user feedback. Nobody can say if a change made answers better or worse.
- No check for personal data or for prompt attacks ("ignore your rules and...").

### P3: MLOps is out of scope

**MLOps:** the same work for classic ML models. aicookbook does not cover it (decided 2026-12-17). It is for AI (agentic) apps only.

## 4. Success metrics

| Metric | Target | How we check it |
|---|---|---|
| API keys in SDK code and examples | 0 | Search the repo. All sign-in goes through Entra ID |
| Sign-ins for one request | 1 (aikit: 11) | Real check: count token requests in the logs |
| Calls traced | 100% of calls made through aicookbook | Run each example. Every call shows in Phoenix |
| Hybrid search recall | "house near forest fires" finds the wildfire document in the top 3 | Real check on AI Search |
| Agent step limit | An agent stops at its limit, with a clear error | Unit test |
| Unit tests | Run with no Azure and no network | Run `pytest` with the network off |
| Install | `pip install aicookbook` works in an empty project | Release check (A9) |

## 5. Non-goals for v0.1

A **non-goal** is something we choose *not* to do, so the scope stays small.

| Non-goal | Why not now |
|---|---|
| No app, no user interface | The SDK is the product. Examples show how to use it |
| No other clouds | Azure first. The folder layout keeps a door open for later |
| No open-source vector database | Azure AI Search does the job and supports Entra ID sign-in |
| No deployment tools, no CI/CD | Each app deploys in its own way |
| No self-hosted models | Models come from Microsoft Foundry |
| No business logic | The SDK has no words from one business (for example insurance). It is for any project |

## 6. Constraints

- **Azure only.** Models come from **Microsoft Foundry only**, from any provider that Foundry offers.
- **Entra ID for all sign-in.** API keys are off. Code uses `DefaultAzureCredential`, which finds the right identity: your Azure CLI login on a laptop, a managed identity in Azure.
- **No credentials in the SDK.** Each user brings their own Azure.
- **Settings from environment variables.** No secrets in code or in git.
- **Fake data only** in tests, examples and checks.
- **The AI recommends. A human decides.** The SDK gives a way to pause an agent for human approval.
- **Simple code.** A Python beginner can read each file from top to bottom.

## 7. What "done" looks like for v0.1

- aicookbook 0.1.0 is on PyPI, with 37 public functions (see the [design note](design-note.md)).
- Every public function has a unit test, an example script and a one-line row in the README.
- Every function that calls Azure has an optional real check, and the check passed once.
- The success metrics in section 4 are met.
