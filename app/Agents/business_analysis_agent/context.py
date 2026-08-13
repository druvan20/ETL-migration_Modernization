"""Shared scratchpad and handoff context for BA agent execution."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field

from .kb.rag import RetrievedContext


class ScratchpadNote(BaseModel):
    """A node-level scratchpad entry."""

    model_config = ConfigDict(extra="forbid")

    node: str
    message: str
    created_at_utc: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    evidence_refs: list[str] = Field(default_factory=list)


class MigrationScratchpad(BaseModel):
    """Pydantic scratchpad shared by planner, workers, critic, and HITL."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    pipeline_id: str
    source_report_id: str
    plan_steps: list[str] = Field(default_factory=list)
    notes: list[ScratchpadNote] = Field(default_factory=list)
    rag_contexts: dict[str, list[RetrievedContext]] = Field(default_factory=dict)
    revision_count: int = 0

    def add_note(self, node: str, message: str, evidence_refs: list[str] | None = None) -> None:
        self.notes.append(
            ScratchpadNote(
                node=node,
                message=message,
                evidence_refs=evidence_refs or [],
            )
        )


class ArchitectureAgentHandoff(BaseModel):
    """Machine-readable handoff payload for the next Architecture Agent."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    pipeline_id: str
    future_state_brief_json_ref: str
    future_state_brief_markdown_ref: str
    ranked_target_options: list[str]
    architecture_decisions_needed: list[str]
    non_functional_constraints: list[str]
    data_governance_requirements: list[str]
    sizing_assumptions_to_validate: list[str]
    hitl_required: bool
    hitl_reasons: list[str] = Field(default_factory=list)

