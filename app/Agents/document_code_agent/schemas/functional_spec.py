# filename: schemas/functional_spec.py

"""Pydantic models for the Functional Specification draft state."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ExecutiveSummary(BaseModel):
    pipeline_name: str
    summary: str
    business_purpose: str
    primary_consumers: list[str] = Field(default_factory=list)


class DataFlowNarrative(BaseModel):
    narrative: str
    steps: list[str] = Field(default_factory=list)


class MermaidDiagram(BaseModel):
    diagram_type: str  # "flowchart" or "sequence"
    mermaid_source: str


class GlossaryEntry(BaseModel):
    term: str
    definition: str
    related_columns: list[str] = Field(default_factory=list)


class BusinessConstraint(BaseModel):
    constraint_id: str
    business_rule_id: str | None = None
    description: str
    origin: str | None = None
    origin_source_ref: str | None = None
    migration_note: str | None = None
    priority: str = "Medium"
    evidence_status: str = "source_backed"


class DQRiskSummary(BaseModel):
    risks: list[str] = Field(default_factory=list)
    narrative: str = ""


class PipelineOwnership(BaseModel):
    domain: str | None = None
    consumers: list[str] = Field(default_factory=list)
    compliance_context: list[str] = Field(default_factory=list)
    inferred_owner: str | None = None


class FunctionalSpecDraft(BaseModel):
    model_config = ConfigDict(extra="allow")

    executive_summary: ExecutiveSummary | None = None
    data_flow_narrative: DataFlowNarrative | None = None
    diagrams: list[MermaidDiagram] = Field(default_factory=list)
    glossary: list[GlossaryEntry] = Field(default_factory=list)
    constraints: list[BusinessConstraint] = Field(default_factory=list)
    dq_risk_summary: DQRiskSummary | None = None
    ownership: PipelineOwnership | None = None
