---
title: Vpa
emoji: 🛡️
colorFrom: blue
colorTo: indigo
sdk: docker
pinned: false
---

# VPA OpenEnv

VPA OpenEnv is a deterministic security patching environment for the OpenEnv hackathon track. The agent receives a vulnerable mini-repository, a concrete vulnerability report, and a set of behavioral constraints. It responds with file replacements, and the environment grades the patch with deterministic task-specific checks.

## Why this environment

The task models a real review-and-remediation workflow instead of a toy game. Security teams routinely patch hardcoded secrets, SQL injection bugs, and filesystem traversal issues under time pressure while preserving behavior. This environment turns that workflow into an RL-compatible loop with typed actions, dense rewards, and reproducible graders.

## Task Suite

There are three built-in tasks with increasing difficulty:

1. `easy-secret-rotation`: remove a committed payment secret and replace it with an environment lookup.
2. `medium-sql-parameterization`: patch a SQL injection bug without breaking the query contract.
3. `hard-path-traversal`: constrain file reads to a safe root and reject traversal attempts.

Each task returns a normalized score in the `0.0` to `1.0` range plus a per-check breakdown and unresolved findings.

## Action Space

The environment expects a typed `VpaAction`:

```python
VpaAction(
    file_updates={"app.py": "full replacement contents"},
    submit=False,
    notes="optional summary",
)
```

`file_updates` is a mapping from relative file path to the full replacement file content. This keeps the action space deterministic and easy to grade while still modeling real patch application.

## Observation Space

`VpaObservation` contains:

- `task_id` and `difficulty`
- `vulnerability_report`
- `repo_files`
- `tests`
- `score`
- `score_breakdown`
- `remaining_findings`
- `last_patch_result`

The environment also exposes `state()` with the active repo snapshot, score, step count, and episode metadata.

## Reward Design

Reward is shaped as the delta between the previous score and the newly graded score. This gives the agent immediate feedback for partial progress instead of a pure terminal reward. Episodes terminate when:

- the task reaches `1.0`
- the agent submits
- the step budget is exhausted

## Project Layout

- `src/vpa_env/environment.py`: core OpenEnv environment
- `src/vpa_env/models.py`: typed action/observation/state models
- `src/vpa_env/client.py`: typed client for remote/local use
- `src/vpa_env/server.py`: core FastAPI app created through `openenv.core.env_server.create_app`
- `server/app.py`: validator-compatible wrapper entrypoint
- `inference.py`: baseline OpenAI-client inference script
- `openenv.yaml`: submission metadata
- `Dockerfile`: container entrypoint

## Setup

```bash
uv sync
```

Run the server locally:

```bash
uv run python -m server.app
```

Inspect it through the built-in OpenEnv endpoints on `http://127.0.0.1:8000`.

## Baseline Inference

The root `inference.py` follows the submission requirement and uses the OpenAI client. It expects:

- `VPA_API_BASE_URL`: base URL for the environment server, default `http://0.0.0.0:8000`
- `OPENAI_API_URL` or `NEBIUS_TOKEN_FACTORY_URL`: OpenAI-compatible API base URL. Use `https://api.openai.com/v1` if you want to run against the real OpenAI API(you are using `OPENAI_API_KEY` not `NEBIUS_TOKEN_FACTORY_URL`) Otherwise, use `https://api.tokenfactory.nebius.com/v1/`(Nebius).
- `MODEL_NAME`: model identifier used for `chat.completions.create` calls, e.g. `gpt-4o-mini`.
- `NEBIUS_API_KEY` or `OPENAI_API_KEY`: API key for the OpenAI-compatible endpoint.

Run it with:

```bash
OPENAI_API_URL=https://api.openai.com/v1 MODEL_NAME=gpt-4o-mini OPENAI_API_KEY=... uv run python inference.py
```
or, - if you want to run against Nebius, (let's say you want to use `NousResearch/Hermes-4-70B` model)
```bash
NEBIUS_TOKEN_FACTORY_URL=https://api.tokenfactory.nebius.com/v1/ MODEL_NAME=NousResearch/Hermes-4-70B NEBIUS_API_KEY=... uv run python inference.py
```

## Validation

```bash
uv run pytest
uv run openenv validate
```

## Docker

Build and run locally:

```bash
docker build -t vpa-env .
docker run --rm -p 8000:8000 vpa-env
```
