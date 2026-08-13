
# filename: schemas/migration_context.py

"""Migration Context — the shared, append-only state object for LangGraph.

Per LLD §6: the Migration Context is a Pydantic model treated as the single
source of truth across all nodes. Node functions read from it, write to it,
and the orchestrator inspects it after Node 5.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .analysis_package import AnalysisPackage
from .approval_gate import ApprovalGate
from .functional_spec import FunctionalSpecDraft
from .technical_spec import TechnicalSpecDraft


class AgentPhaseStatus(str, Enum):
    INITIALISED = "INITIALISED"
    VALIDATING = "VALIDATING"
    BUILDING_TECH_SPEC = "BUILDING_TECH_SPEC"
    BUILDING_FUNC_SPEC = "BUILDING_FUNC_SPEC"
    CROSS_VALIDATING = "CROSS_VALIDATING"
    PATCHING = "PATCHING"
    WRITING_OUTPUTS = "WRITING_OUTPUTS"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    FAILED = "FAILED"


class DocumentationRefs(BaseModel):
    technical_specification: str | None = None
    functional_specification: str | None = None
    technical_specification_json: str | None = None
    functional_specification_json: str | None = None
    metadata_sidecar: str | None = None
    version_number: int = 0


class CrossValidationCheckResult(BaseModel):
    check_id: str
    name: str
    passed: bool
    details: str | None = None
    patch_target: str | None = None  # "tech_spec" | "func_spec" | None


class TraceEventRecord(BaseModel):
    timestamp: datetime
    node: str
    event: str
    payload: dict[str, Any] = Field(default_factory=dict)


class MigrationContextState(BaseModel):
    """Top-level LangGraph state. Append-only by convention — nodes assign new
    values to fields, never mutate nested lists in place outside their owner node.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    # ---- Identifiers ----
    pipeline_id: str
    run_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # ---- Agent 1 handoff ----
    analysis_package: AnalysisPackage

    # ---- Agent 2 work products ----
    technical_spec_draft: TechnicalSpecDraft = Field(default_factory=TechnicalSpecDraft)
    functional_spec_draft: FunctionalSpecDraft = Field(default_factory=FunctionalSpecDraft)

    # ---- Cross-validation + patch loop control ----
    cross_validation_results: list[CrossValidationCheckResult] = Field(default_factory=list)
    cross_validation_warnings: list[CrossValidationCheckResult] = Field(default_factory=list)
    patch_targets: list[str] = Field(default_factory=list)  # nodes to re-enter
    patch_attempts: dict[str, int] = Field(default_factory=dict)

    # ---- Output references ----
    documentation: DocumentationRefs = Field(default_factory=DocumentationRefs)

    # ---- Approval (orchestrator-managed) ----
    approval_gate: ApprovalGate = Field(default_factory=ApprovalGate)

    # ---- Run state ----
    agent_phase_status: AgentPhaseStatus = AgentPhaseStatus.INITIALISED
    trace_events: list[TraceEventRecord] = Field(default_factory=list)
    token_usage_total: dict[str, int] = Field(
        default_factory=lambda: {"input_tokens": 0, "output_tokens": 0}
    )
    errors: list[dict[str, Any]] = Field(default_factory=list)

    # --------------------------------------------------------------------- #
    # Checkpointing                                                          #
    # --------------------------------------------------------------------- #
    def checkpoint(self, checkpoint_dir: Path, label: str) -> Path:
        """Persist the current state to a JSON file. Append-only on disk."""
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        path = checkpoint_dir / f"{self.run_id}_{label}_{ts}.json"
        path.write_text(
            self.model_dump_json(indent=2, exclude_none=False),
            encoding="utf-8",
        )
        return path

    @classmethod
    def from_checkpoint(cls, path: Path) -> "MigrationContextState":
        return cls.model_validate(json.loads(path.read_text(encoding="utf-8")))
