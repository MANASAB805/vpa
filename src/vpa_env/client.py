from __future__ import annotations

from typing import Any

from openenv.core import EnvClient
from openenv.core.client_types import StepResult

from .models import VpaAction, VpaObservation, VpaState


class VpaEnv(EnvClient[VpaAction, VpaObservation, VpaState]):
    """Typed client for the VPA OpenEnv server."""

    def _step_payload(self, action: VpaAction) -> dict[str, Any]:
        return action.model_dump()

    def _parse_result(self, payload: dict[str, Any]) -> StepResult[VpaObservation]:
        obs_data = payload.get("observation", {})
        observation = VpaObservation(
            task_id=obs_data.get("task_id", ""),
            difficulty=obs_data.get("difficulty", ""),
            vulnerability_report=obs_data.get("vulnerability_report", ""),
            repo_files=obs_data.get("repo_files", {}),
            tests=obs_data.get("tests", []),
            score=obs_data.get("score", 0.0),
            score_breakdown=obs_data.get("score_breakdown", {}),
            remaining_findings=obs_data.get("remaining_findings", []),
            last_patch_result=obs_data.get("last_patch_result", ""),
            reward=payload.get("reward"),
            done=payload.get("done", False),
            metadata=obs_data.get("metadata", {}),
        )
        return StepResult(
            observation=observation,
            reward=payload.get("reward"),
            done=payload.get("done", False),
        )

    def _parse_state(self, payload: dict[str, Any]) -> VpaState:
        return VpaState.model_validate(payload)
