from __future__ import annotations

import json
import os
import sys
import threading
import time
from typing import Any

# Ensure src/ (vpa_env) and the project root (server/) are always importable,
# regardless of how/where this script is invoked (e.g. /tmp/workspace by the validator).
_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in [_HERE, os.path.join(_HERE, "src")]:
    if _p not in sys.path:
        sys.path.insert(0, _p)


import httpx

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from openai import OpenAI

from vpa_env import VpaAction, VpaEnv
from vpa_env.tasks import DEFAULT_TASK_SEQUENCE

SYSTEM_PROMPT = """
You are patching security vulnerabilities in small Python repositories.
Return JSON only with this schema:
{
  "file_updates": {"relative/path.py": "full new file contents"},
  "submit": false,
  "notes": "short explanation"
}
Never omit required keys. Preserve the existing behavior while fixing the vulnerability.
""".strip()


# ---------------------------------------------------------------------------
# Structured stdout logging (required by hackathon evaluation harness)
# ---------------------------------------------------------------------------

def log_start(task_id: str) -> None:
    print(f"[START] task_id={task_id}", flush=True)


def log_step(step: int, reward: float, score: float, done: bool) -> None:
    print(
        f"[STEP] step={step} reward={reward:+.3f} score={score:.3f} done={done}",
        flush=True,
    )


def log_end(task_id: str, score: float, steps: int) -> None:
    print(
        f"[END] task_id={task_id} score={score:.3f} steps={steps}",
        flush=True,
    )


# ---------------------------------------------------------------------------
# Prompt helpers
# ---------------------------------------------------------------------------

def build_user_prompt(observation: dict[str, Any]) -> str:
    repo_listing = "\n\n".join(
        f"FILE: {path}\n{content}" for path, content in observation["repo_files"].items()
    )
    tests = "\n".join(f"- {item}" for item in observation["tests"])
    findings = "\n".join(f"- {item}" for item in observation["remaining_findings"]) or "- none"
    return f"""
Task: {observation["task_id"]} ({observation["difficulty"]})

Vulnerability report:
{observation["vulnerability_report"]}

Current score: {observation["score"]}
Remaining findings:
{findings}

Behavior to preserve:
{tests}

Repository:
{repo_listing}
""".strip()


def parse_action(response_text: str) -> dict[str, Any]:
    start = response_text.find("{")
    end = response_text.rfind("}")
    if start == -1 or end == -1 or end < start:
        return {"file_updates": {}, "submit": True, "notes": "Model response was not valid JSON."}
    try:
        payload = json.loads(response_text[start : end + 1])
    except json.JSONDecodeError:
        return {"file_updates": {}, "submit": True, "notes": "Model response was not parseable JSON."}

    return {
        "file_updates": payload.get("file_updates", {}),
        "submit": bool(payload.get("submit", False)),
        "notes": str(payload.get("notes", "")),
    }


# ---------------------------------------------------------------------------
# Server management
# ---------------------------------------------------------------------------

def start_server() -> None:
    """Start the VPA server in a background daemon thread."""
    from server.app import main as run_server  # noqa: PLC0415

    thread = threading.Thread(target=run_server, daemon=True)
    thread.start()


def wait_for_server(url: str, timeout: int = 60) -> None:
    """Block until the server responds or timeout is reached."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.get(f"{url}/health", timeout=2)
            if r.status_code < 500:
                print(f"VPA server ready at {url}", flush=True)
                return
        except (httpx.TransportError, httpx.ConnectError):
            pass
        time.sleep(1)
    raise RuntimeError(f"VPA server did not start within {timeout}s")


# ---------------------------------------------------------------------------
# Main inference loop
# ---------------------------------------------------------------------------

async def main() -> None:
    vpa_base_url = os.environ.get("VPA_API_BASE_URL", "http://0.0.0.0:8000")

    if not os.environ.get("VPA_API_BASE_URL"):
        print("Starting VPA server in background...", flush=True)
        start_server()
        wait_for_server(vpa_base_url)

    ai_base_url = os.environ.get("API_BASE_URL", "https://api.openai.com/v1")
    model_name = os.environ.get("MODEL_NAME", "gpt-4o-mini")
    # HF_TOKEN is the primary key (hackathon requirement); fall back to API_KEY
    api_key = os.getenv("HF_TOKEN") or os.getenv("API_KEY")

    if not api_key:
        raise RuntimeError(
            "Set HF_TOKEN (or API_KEY) and API_BASE_URL env vars before running inference.py."
        )
    if not model_name:
        raise RuntimeError("Set MODEL_NAME env var to run inference")

    client = OpenAI(base_url=ai_base_url, api_key=api_key)
    env = VpaEnv(base_url=vpa_base_url)

    try:
        task_scores: list[float] = []

        for task_id in DEFAULT_TASK_SEQUENCE:
            result = await env.reset(task_id=task_id)
            observation = result.observation.model_dump()

            # --- [START] marker --------------------------------------------------
            log_start(task_id)

            steps_taken = 0
            for step in range(1, 6):
                steps_taken = step

                try:
                    completion = client.chat.completions.create(
                        model=model_name,
                        temperature=0.1,
                        max_tokens=900,
                        messages=[
                            {"role": "system", "content": SYSTEM_PROMPT},
                            {"role": "user", "content": build_user_prompt(observation)},
                        ],
                    )
                    response_text = completion.choices[0].message.content or "{}"
                except Exception as exc:  # noqa: BLE001
                    print(f"Model request failed ({exc}). Using empty fallback.", flush=True)
                    response_text = '{"file_updates": {}, "submit": true, "notes": "API error"}'

                action_payload = parse_action(response_text)
                action = VpaAction(**action_payload)

                result = await env.step(action)
                observation = result.observation.model_dump()

                # --- [STEP] marker -----------------------------------------------
                log_step(
                    step=step,
                    reward=result.reward,
                    score=observation["score"],
                    done=result.done,
                )

                if result.done or observation["score"] >= 1.0:
                    break

            final_score = float(observation["score"])
            task_scores.append(final_score)

            # --- [END] marker ----------------------------------------------------
            log_end(task_id=task_id, score=final_score, steps=steps_taken)

        mean_score = sum(task_scores) / len(task_scores)
        print(f"\nmean_score={mean_score:.3f}", flush=True)

    finally:
        await env.close()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
