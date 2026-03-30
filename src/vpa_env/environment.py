from __future__ import annotations

import random
import uuid
from typing import Any

from openenv.core.env_server import Environment

from .models import VpaAction, VpaObservation, VpaState
from .tasks import DEFAULT_TASK_SEQUENCE, TASKS, TaskEvaluation, TaskSpec


class VpaEnvironment(Environment[VpaAction, VpaObservation, VpaState]):
    """Deterministic environment for patching security flaws in small codebases."""

    SUPPORTS_CONCURRENT_SESSIONS = True

    def __init__(self, max_steps: int = 5):
        super().__init__()
        self._max_steps = max_steps
        self._rng = random.Random(0)
        self._task: TaskSpec | None = None
        self._repo_files: dict[str, str] = {}
        self._last_result = "Environment initialized."
        self._state = VpaState(max_steps=max_steps)
        self._previous_score = 0.0

    def reset(
        self,
        seed: int | None = None,
        episode_id: str | None = None,
        **kwargs: Any,
    ) -> VpaObservation:
        if seed is not None:
            self._rng.seed(seed)

        task_id = kwargs.get("task_id")
        difficulty = kwargs.get("difficulty")
        self._task = self._select_task(task_id=task_id, difficulty=difficulty)
        self._repo_files = dict(self._task.initial_files)
        self._last_result = "Task loaded. No patch has been applied yet."
        evaluation = self._evaluate()
        self._previous_score = evaluation.score
        self._state = VpaState(
            episode_id=episode_id or str(uuid.uuid4()),
            step_count=0,
            task_id=self._task.task_id,
            difficulty=self._task.difficulty,
            max_steps=self._max_steps,
            score=evaluation.score,
            solved=evaluation.score >= 1.0,
            repo_files=dict(self._repo_files),
        )
        return self._build_observation(evaluation=evaluation, reward=0.0, done=False)

    def step(
        self,
        action: VpaAction,
        timeout_s: float | None = None,
        **kwargs: Any,
    ) -> VpaObservation:
        if self._task is None:
            raise RuntimeError("reset() must be called before step().")

        del timeout_s, kwargs
        self._state.step_count += 1
        touched_paths: list[str] = []

        if action.file_updates:
            unknown_paths = sorted(
                path for path in action.file_updates if path not in self._repo_files
            )
            if unknown_paths:
                self._last_result = (
                    "Rejected update. Unknown files: " + ", ".join(unknown_paths)
                )
            else:
                for path, content in action.file_updates.items():
                    self._repo_files[path] = content
                    touched_paths.append(path)
                self._last_result = (
                    "Applied patch to " + ", ".join(touched_paths)
                    if touched_paths
                    else "No file changes were supplied."
                )
        else:
            self._last_result = "No file changes were supplied."

        if action.notes:
            self._last_result = f"{self._last_result} Notes: {action.notes.strip()}"

        evaluation = self._evaluate()
        reward = round(evaluation.score - self._previous_score, 3)
        self._previous_score = evaluation.score

        solved = evaluation.score >= 1.0
        exhausted = self._state.step_count >= self._max_steps
        done = solved or action.submit or exhausted
        if done and not solved and exhausted:
            self._last_result = f"{self._last_result} Step budget exhausted."

        self._state.score = evaluation.score
        self._state.solved = solved
        self._state.repo_files = dict(self._repo_files)

        return self._build_observation(evaluation=evaluation, reward=reward, done=done)

    @property
    def state(self) -> VpaState:
        return self._state

    def _select_task(
        self,
        task_id: str | None = None,
        difficulty: str | None = None,
    ) -> TaskSpec:
        if task_id:
            try:
                return TASKS[task_id]
            except KeyError as exc:
                available = ", ".join(sorted(TASKS))
                raise ValueError(f"Unknown task_id '{task_id}'. Available: {available}") from exc

        if difficulty:
            for candidate_id in DEFAULT_TASK_SEQUENCE:
                candidate = TASKS[candidate_id]
                if candidate.difficulty == difficulty:
                    return candidate
            raise ValueError(f"No task available for difficulty '{difficulty}'.")

        return TASKS[self._rng.choice(DEFAULT_TASK_SEQUENCE)]

    def _evaluate(self) -> TaskEvaluation:
        if self._task is None:
            raise RuntimeError("No active task to evaluate.")
        return self._task.evaluator(dict(self._repo_files))

    def _build_observation(
        self,
        evaluation: TaskEvaluation,
        reward: float,
        done: bool,
    ) -> VpaObservation:
        if self._task is None:
            raise RuntimeError("No active task for observation generation.")

        return VpaObservation(
            task_id=self._task.task_id,
            difficulty=self._task.difficulty,
            vulnerability_report=self._task.vulnerability_report,
            repo_files=dict(self._repo_files),
            tests=list(self._task.tests),
            score=evaluation.score,
            score_breakdown=dict(evaluation.breakdown),
            remaining_findings=list(evaluation.findings),
            last_patch_result=self._last_result,
            reward=reward,
            done=done,
            metadata={
                "task_title": self._task.title,
                "step_count": self._state.step_count,
                "max_steps": self._max_steps,
                "available_tasks": DEFAULT_TASK_SEQUENCE,
            },
        )
