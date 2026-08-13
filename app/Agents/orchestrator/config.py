from __future__ import annotations

import os
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, Field, field_validator

from app.mmis_global_state import ExecutionMode


class GateID(str, Enum):
    HUMAN_GATEWAY = "human_gateway"
    MACRO_REVIEW_GATEWAY = "macro_review_gateway"
    AGENT_4_REVIEW = "agent_4_review"
    MACRO_GATE_3 = "macro_gate_3"
    MACRO_GATE_4 = "macro_gate_4"
    MACRO_GATE_5 = "macro_gate_5"


class GateConfig(BaseModel):
    """Controls which global HITL gates are active for a run."""

    human_gateway_required: bool = True
    macro_review_gateway_required: bool = True
    agent_4_review_required: bool = True
    macro_gate_3_required: bool = True
    macro_gate_4_required: bool = True
    macro_gate_5_required: bool = True
    auto_approve_gates_in_dev: bool = False

    def is_required(self, gate_id: GateID | str) -> bool:
        gate = GateID(gate_id)
        required_by_gate = {
            GateID.HUMAN_GATEWAY: self.human_gateway_required,
            GateID.MACRO_REVIEW_GATEWAY: self.macro_review_gateway_required,
            GateID.AGENT_4_REVIEW: self.agent_4_review_required,
            GateID.MACRO_GATE_3: self.macro_gate_3_required,
            GateID.MACRO_GATE_4: self.macro_gate_4_required,
            GateID.MACRO_GATE_5: self.macro_gate_5_required,
        }
        return required_by_gate[gate]

    def should_auto_approve(self, gate_id: GateID | str, mode: ExecutionMode) -> bool:
        return (
            mode == ExecutionMode.DEV
            and self.auto_approve_gates_in_dev
            and self.is_required(gate_id)
        )


class OrchestratorConfig(BaseModel):
    """Runtime configuration for the high-level MMIS orchestrator."""

    mode: ExecutionMode = ExecutionMode.DEV
    workspace_root: Path = Path("workspace")
    max_agent_retries: int = Field(default=2, ge=0)
    max_gate_retries: int = Field(default=2, ge=0)
    gates: GateConfig = Field(default_factory=GateConfig)

    @field_validator("workspace_root")
    @classmethod
    def workspace_root_must_not_be_empty(cls, value: Path) -> Path:
        if not str(value).strip():
            raise ValueError("workspace_root must not be empty")
        return value


def load_orchestrator_config() -> OrchestratorConfig:
    """Load orchestrator config from environment variables.

    Docker, local dev, and CI can all use the same code path by setting MMIS_*
    variables. Defaults are intentionally useful for local development.
    """

    mode_value = os.getenv("MMIS_MODE") or os.getenv("DEPLOYMENT_ENV", "dev")
    return OrchestratorConfig(
        mode=ExecutionMode(mode_value.lower()),
        workspace_root=Path(os.getenv("MMIS_WORKSPACE_ROOT", "workspace")),
        max_agent_retries=_env_int("MMIS_MAX_AGENT_RETRIES", 2),
        max_gate_retries=_env_int("MMIS_MAX_GATE_RETRIES", 2),
        gates=GateConfig(
            human_gateway_required=_env_bool("MMIS_HUMAN_GATEWAY_REQUIRED", True),
            macro_review_gateway_required=_env_bool(
                "MMIS_MACRO_REVIEW_GATEWAY_REQUIRED",
                True,
            ),
            agent_4_review_required=_env_bool("MMIS_AGENT_4_REVIEW_REQUIRED", True),
            macro_gate_3_required=_env_bool("MMIS_MACRO_GATE_3_REQUIRED", True),
            macro_gate_4_required=_env_bool("MMIS_MACRO_GATE_4_REQUIRED", True),
            macro_gate_5_required=_env_bool("MMIS_MACRO_GATE_5_REQUIRED", True),
            auto_approve_gates_in_dev=_env_bool(
                "MMIS_AUTO_APPROVE_GATES_IN_DEV",
                False,
            ),
        ),
    )


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    return int(value.strip())
