# filename: schemas/technical_spec.py

"""Pydantic models for the Technical Specification draft state."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SchemaDefinition(BaseModel):
    model_config = ConfigDict(extra="allow")
    table: str
    columns: list[dict[str, Any]] = Field(default_factory=list)
    key_columns: list[str] = Field(default_factory=list)
    pii_columns: list[str] = Field(default_factory=list)
    row_count_estimate: int | None = None
    row_count_peak: int | None = None


class ColumnLineageRow(BaseModel):
    model_config = ConfigDict(extra="allow")
    target_table: str
    target_column: str
    source_tables: list[str] = Field(default_factory=list)
    source_columns: list[str] = Field(default_factory=list)
    transformation: str | None = None
    via_step: str | None = None


class ExecutionOrder(BaseModel):
    model_config = ConfigDict(extra="allow")
    order: list[str] = Field(default_factory=list)
    parallelisable_steps: list[str] = Field(default_factory=list)
    frequency: str | None = None
    avg_runtime_minutes: float | None = None
    sla_minutes: float | None = None


class LowConfidenceFlag(BaseModel):
    element_id: str
    score: float
    category: str = "unknown"
    note: str | None = None


class PseudocodeBlock(BaseModel):
    step_id: str
    language: str = "pseudocode"
    code: str
    notes: str | None = None
    confidence: str | None = None


class DataQualityIssue(BaseModel):
    issue_id: str
    severity: str
    location: str | None = None
    description: str
    recommendation: str | None = None


class ErrorHandlingPatternOut(BaseModel):
    pattern_id: str
    location: str
    behaviour: str
    risk: str | None = None


class TechnicalSpecDraft(BaseModel):
    model_config = ConfigDict(extra="allow")

    schema_definitions: list[SchemaDefinition] = Field(default_factory=list)
    lineage: list[ColumnLineageRow] = Field(default_factory=list)
    execution_order: ExecutionOrder = Field(default_factory=ExecutionOrder)
    low_confidence_flags: list[LowConfidenceFlag] = Field(default_factory=list)
    pseudocode: list[PseudocodeBlock] = Field(default_factory=list)
    dq_issues: list[DataQualityIssue] = Field(default_factory=list)
    error_patterns: list[ErrorHandlingPatternOut] = Field(default_factory=list)
