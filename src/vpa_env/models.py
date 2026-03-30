from pydantic import Field

from openenv.core.env_server.types import Action, Observation, State


class VpaAction(Action):
    """Patch proposal for the active vulnerability remediation task."""

    file_updates: dict[str, str] = Field(
        default_factory=dict,
        description="Mapping of relative file path to full replacement content.",
    )
    submit: bool = Field(
        default=False,
        description="Signal that the agent wants the current patch graded as final.",
    )
    notes: str = Field(
        default="",
        description="Short reasoning or summary of the intended change.",
    )


class VpaObservation(Observation):
    """Agent-visible repo snapshot plus deterministic grading feedback."""

    task_id: str = Field(..., description="Unique identifier for the active task.")
    difficulty: str = Field(..., description="Difficulty bucket for the current task.")
    vulnerability_report: str = Field(..., description="Security issue description.")
    repo_files: dict[str, str] = Field(
        default_factory=dict,
        description="Current repository files visible to the agent.",
    )
    tests: list[str] = Field(
        default_factory=list,
        description="Behavioral expectations the patch must preserve.",
    )
    score: float = Field(default=0.0, description="Current normalized task score.")
    score_breakdown: dict[str, float] = Field(
        default_factory=dict,
        description="Per-check contribution breakdown.",
    )
    remaining_findings: list[str] = Field(
        default_factory=list,
        description="Unresolved issues preventing full credit.",
    )
    last_patch_result: str = Field(
        default="",
        description="Outcome summary for the most recent action.",
    )


class VpaState(State):
    """Serializable internal state for the current task episode."""

    task_id: str | None = Field(default=None, description="Current task identifier.")
    difficulty: str | None = Field(default=None, description="Current task difficulty.")
    max_steps: int = Field(default=5, description="Episode step budget.")
    score: float = Field(default=0.0, description="Current task score.")
    solved: bool = Field(default=False, description="Whether the task is fully solved.")
    repo_files: dict[str, str] = Field(
        default_factory=dict,
        description="Current working copy for the active task.",
    )
