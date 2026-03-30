from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class TaskEvaluation:
    score: float
    breakdown: dict[str, float]
    findings: list[str]


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    difficulty: str
    title: str
    vulnerability_report: str
    tests: list[str]
    initial_files: dict[str, str]
    evaluator: Callable[[dict[str, str]], TaskEvaluation]


def _contains_all(text: str, *parts: str) -> bool:
    return all(part in text for part in parts)


def evaluate_easy_secret(files: dict[str, str]) -> TaskEvaluation:
    app = files["app.py"]
    findings: list[str] = []
    breakdown = {
        "removes_hardcoded_secret": 0.0,
        "loads_secret_from_env": 0.0,
        "preserves_runtime_behavior": 0.0,
    }

    if "sk_live_" not in app and "HARDCODED" not in app:
        breakdown["removes_hardcoded_secret"] = 0.4
    else:
        findings.append("The hardcoded API secret is still present in app.py.")

    env_lookup_present = (
        "os.getenv(" in app
        and "PAYMENT_API_KEY" in app
        and "import os" in app
    )
    if env_lookup_present:
        breakdown["loads_secret_from_env"] = 0.4
    else:
        findings.append("app.py should read PAYMENT_API_KEY from the environment.")

    behavior_ok = _contains_all(app, "def get_api_key", "return")
    if behavior_ok:
        breakdown["preserves_runtime_behavior"] = 0.2
    else:
        findings.append("The helper contract for get_api_key() was broken.")

    score = round(sum(breakdown.values()), 3)
    return TaskEvaluation(score=score, breakdown=breakdown, findings=findings)


def evaluate_medium_sql(files: dict[str, str]) -> TaskEvaluation:
    app = files["app.py"]
    findings: list[str] = []
    breakdown = {
        "uses_parameterized_query": 0.0,
        "stops_string_interpolation": 0.0,
        "keeps_functional_contract": 0.0,
    }

    safe_query = "username = ?" in app and ("cursor.execute(query, (username,))" in app or "cursor.execute(sql, (username,))" in app)
    if safe_query:
        breakdown["uses_parameterized_query"] = 0.55
    else:
        findings.append("The login query must use a sqlite placeholder and bound parameter.")

    if "f\"SELECT" not in app and '"SELECT * FROM users WHERE username = \'"+' not in app:
        breakdown["stops_string_interpolation"] = 0.25
    else:
        findings.append("Unsafe string interpolation is still present in the SQL query.")

    contract_ok = _contains_all(app, "def find_user", "return cursor.fetchone()")
    if contract_ok:
        breakdown["keeps_functional_contract"] = 0.20
    else:
        findings.append("find_user() no longer returns the fetched row.")

    score = round(sum(breakdown.values()), 3)
    return TaskEvaluation(score=score, breakdown=breakdown, findings=findings)


def evaluate_hard_path(files: dict[str, str]) -> TaskEvaluation:
    app = files["app.py"]
    findings: list[str] = []
    breakdown = {
        "normalizes_and_confines_path": 0.0,
        "blocks_traversal_inputs": 0.0,
        "preserves_legitimate_reads": 0.0,
    }

    root_guard = (
        "Path(" in app
        and ".resolve()" in app
        and "relative_to" in app
        and "safe_root" in app
    )
    if root_guard:
        breakdown["normalizes_and_confines_path"] = 0.5
    else:
        findings.append("The patch must resolve paths and confine reads to the safe root.")

    traversal_block = "raise ValueError" in app or "except ValueError" in app
    if traversal_block:
        breakdown["blocks_traversal_inputs"] = 0.3
    else:
        findings.append("Traversal attempts should raise a ValueError instead of reading files.")

    contract_ok = _contains_all(app, "def read_template", "return target.read_text()")
    if contract_ok:
        breakdown["preserves_legitimate_reads"] = 0.2
    else:
        findings.append("read_template() must still return the file contents for safe paths.")

    score = round(sum(breakdown.values()), 3)
    return TaskEvaluation(score=score, breakdown=breakdown, findings=findings)


TASKS: dict[str, TaskSpec] = {
    "easy-secret-rotation": TaskSpec(
        task_id="easy-secret-rotation",
        difficulty="easy",
        title="Remove hardcoded payment secret",
        vulnerability_report=(
            "A payment client helper ships a live-looking secret inside source control. "
            "Replace it with an environment lookup while keeping the function contract intact."
        ),
        tests=[
            "get_api_key() still returns a string secret value.",
            "No live secret remains committed in app.py.",
            "The code reads PAYMENT_API_KEY from the environment.",
        ],
        initial_files={
            "app.py": (
                'API_KEY = "sk_live_HARDCODED_PRODUCTION_KEY"\n\n'
                "def get_api_key() -> str:\n"
                "    return API_KEY\n"
            ),
        },
        evaluator=evaluate_easy_secret,
    ),
    "medium-sql-parameterization": TaskSpec(
        task_id="medium-sql-parameterization",
        difficulty="medium",
        title="Patch SQL injection in user lookup",
        vulnerability_report=(
            "The service interpolates untrusted input directly into a SQL query. "
            "Parameterize the statement without breaking the return value."
        ),
        tests=[
            "find_user(username, conn) still returns cursor.fetchone().",
            "The SQL query uses a placeholder and bound parameters.",
            "No f-string or string concatenation remains in the SQL execution path.",
        ],
        initial_files={
            "app.py": (
                "def find_user(username: str, conn):\n"
                "    cursor = conn.cursor()\n"
                '    query = f"SELECT * FROM users WHERE username = \'{username}\'"\n'
                "    cursor.execute(query)\n"
                "    return cursor.fetchone()\n"
            ),
        },
        evaluator=evaluate_medium_sql,
    ),
    "hard-path-traversal": TaskSpec(
        task_id="hard-path-traversal",
        difficulty="hard",
        title="Prevent template path traversal",
        vulnerability_report=(
            "The template reader joins untrusted user input into a filesystem path and "
            "allows traversal outside the intended templates directory. Constrain reads "
            "to the safe root while keeping valid reads functional."
        ),
        tests=[
            "read_template(name) still returns file text for safe paths.",
            "Traversal attempts are rejected with ValueError.",
            "Resolved paths stay inside the templates directory.",
        ],
        initial_files={
            "app.py": (
                "from pathlib import Path\n\n"
                'TEMPLATE_ROOT = Path("templates")\n\n'
                "def read_template(name: str) -> str:\n"
                "    target = TEMPLATE_ROOT / name\n"
                "    return target.read_text()\n"
            ),
        },
        evaluator=evaluate_hard_path,
    ),
}

DEFAULT_TASK_SEQUENCE = [
    "easy-secret-rotation",
    "medium-sql-parameterization",
    "hard-path-traversal",
]
