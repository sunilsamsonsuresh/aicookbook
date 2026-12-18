# ADR-009: MLflow for classic ML models

**Status:** Dropped on 2026-12-17. The SDK is for AI (agentic) apps only, so it has no MLOps and no MLflow.
**Date:** 2026-12-15

## Context

Agentic apps often call a classic ML model as a tool, for example a risk score model. The app must know which model version gave a result. Training runs must record their settings and scores.

## Decision

- Use **MLflow** for training runs and the model registry (the list of saved model versions).
- For v0.1, MLflow runs on the laptop on port 8080 (macOS uses port 5000 for AirPlay). Cost: $0.
- The SDK has three functions: `setup_mlflow()`, `save_model()`, `load_model()`. Apps can also use `mlflow` directly (ADR-002).

## Options considered

| Option | Why not chosen |
|---|---|
| Azure Machine Learning workspace | A new Azure resource with cost and setup. It can host an MLflow server later, with no SDK change |
| Track models by hand | Nobody can say which version gave a score |
| **MLflow on the laptop** | **Chosen.** Free, open source, known from aikit |

## Consequences

**Good**
- Every model has a version. Audit records can name it.
- `MLFLOW_TRACKING_URI` can point to an Azure server later.

**Cost**
- Runs on the laptop are lost if the MLflow files are deleted.
