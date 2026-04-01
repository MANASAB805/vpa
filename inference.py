from __future__ import annotations

import json
import os
from typing import Any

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



async def main() -> None:
    vpa_base_url = os.environ.get("VPA_API_BASE_URL", "http://0.0.0.0:8000")
    ai_base_url = os.environ.get("OPENAI_API_BASE_URL") or os.environ.get("NEBIUS_TOKEN_FACTORY_URL")
    model_name = os.environ["MODEL_NAME"]
    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("NEBIUS_API_KEY")

    if not api_key:
        raise RuntimeError("Set OPENAI_API_KEY and OPENAI_API_BASE_URL or NEBIUS_API_KEY and NEBIUS_TOKEN_FACTORY_URL env vars before running inference.py.")
    if not model_name:
        raise RuntimeError("Set MODEL_NAME env var to run inference")

    client = OpenAI(base_url=ai_base_url, api_key=api_key)
    env = VpaEnv(base_url=vpa_base_url)

    try:
        task_scores: list[float] = []
        for task_id in DEFAULT_TASK_SEQUENCE:
            result = await env.reset(task_id=task_id)
            observation = result.observation.model_dump()
            print(f"\n=== {task_id} ===")

            for step in range(1, 6):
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
                action_payload = parse_action(response_text)
                action = VpaAction(**action_payload)

                result = await env.step(action)
                observation = result.observation.model_dump()
                print(
                    f"step={step} reward={result.reward:+.3f} score={observation['score']:.3f} done={result.done}"
                )
                if result.done or observation["score"] >= 1.0:
                    break

            task_scores.append(float(observation["score"]))
            print(f"final_score={observation['score']:.3f}")

        mean_score = sum(task_scores) / len(task_scores)
        print(f"\nmean_score={mean_score:.3f}")
    finally:
        await env.close()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
