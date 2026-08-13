"""
Output contracts for the Business Analysis & Future-State Agent.

The BA agent produces a ranked future-state decision brief. It does not produce
the deployable architecture; the Architecture Agent owns diagrams, topology,
IAM/networking, deployment phases, and rollback plans.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .enums import ConfidenceLevel, OperationType, Severity


class _OutputBase(BaseModel):
    """Strict base for all agent outputs."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        validate_assignment=True,
    )


class RecommendationSignal(_OutputBase):
    """Traceable recommendation payload used across the brief."""

    title: str
    recommendation: str
    evidence_refs: list[str] = Field(default_factory=list)
    confidence: ConfidenceLevel
    assumptions: list[str] = Field(default_factory=list)
    blocking_decision_required: bool = False


class NormalizationIssue(_OutputBase):
    """Input contract or context normalization finding."""

    field: str
    severity: Literal["error", "warning", "info"]
    message: str
    blocking: bool = False


class InputContractOutput(_OutputBase):
    """Validated, normalized invocation context before worker execution."""

    pipeline_id: str
    source_report_id: str
    schema_version: str
    target_config_present: bool
    target_platform_constraints: list[str] = Field(default_factory=list)
    issues: list[NormalizationIssue] = Field(default_factory=list)
    can_continue: bool


class SynthesisedRule(_OutputBase):
    """A business rule reconciled across structured analysis and specs."""

    rule_id: str
    title: str
    description: str
    rationale: str
    confidence: ConfidenceLevel
    flagged_for_review: bool
    evidence_refs: list[str] = Field(default_factory=list)
    stakeholders: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    blocking_decision_required: bool = False


class BusinessRuleSynthesisOutput(_OutputBase):
    """Business Rule Synthesizer / SME Question Extractor output."""

    rules: list[SynthesisedRule]
    coverage_note: str
    rules_flagged_count: int = Field(ge=0)
    rules_high_confidence_count: int = Field(ge=0)
    open_questions_for_sme: list[str] = Field(default_factory=list)
    recommendations: list[RecommendationSignal] = Field(default_factory=list)


class WorkloadMetric(_OutputBase):
    """Key operational and scale facts extracted from upstream evidence."""

    name: str
    value: str
    evidence_refs: list[str] = Field(default_factory=list)
    confidence: ConfidenceLevel


class WorkloadProfileOutput(_OutputBase):
    """Volume, SLA, frequency, concurrency, and scale constraints."""

    frequency: str
    average_daily_rows: int = Field(ge=0)
    peak_daily_rows: int = Field(ge=0)
    average_runtime_minutes: float = Field(ge=0)
    p99_runtime_minutes: float = Field(ge=0)
    sla_minutes: float = Field(ge=0)
    concurrency_observed: int = Field(ge=0)
    backfill_horizon_months: int | None = Field(default=None, ge=1)
    metrics: list[WorkloadMetric]
    scalability_constraints: list[RecommendationSignal]
    sizing_inputs: dict[str, float | int | str]


class ClassifiedPattern(_OutputBase):
    """A legacy step mapped to a future-state implementation primitive."""

    step_id: str
    legacy_operation: OperationType
    legacy_description: str
    target_primitive: str
    refactor_recommendation: str
    anti_patterns: list[str] = Field(default_factory=list)
    estimated_effort: Literal["S", "M", "L", "XL"]
    evidence_refs: list[str] = Field(default_factory=list)
    confidence: ConfidenceLevel
    assumptions: list[str] = Field(default_factory=list)
    blocking_decision_required: bool = False


class PatternClassificationOutput(_OutputBase):
    """Pattern Classifier output."""

    classifications: list[ClassifiedPattern]
    archetype_summary: str
    high_effort_step_ids: list[str] = Field(default_factory=list)
    recommendations: list[RecommendationSignal] = Field(default_factory=list)


class TargetOption(_OutputBase):
    """One ranked future-state platform option."""

    rank: int = Field(ge=1)
    option_name: str
    platform_family: Literal["gcp", "databricks", "snowflake", "hybrid"]
    services: list[str]
    rationale: str
    constraints: list[str] = Field(default_factory=list)
    best_fit_for: list[str] = Field(default_factory=list)
    tradeoffs: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    confidence: ConfidenceLevel
    assumptions: list[str] = Field(default_factory=list)
    blocking_decision_required: bool = False


class TargetOptionsRankedOutput(_OutputBase):
    """Target Option Mapper output."""

    options: list[TargetOption]
    selected_option_rank: int | None = Field(
        default=None,
        description="Usually None; BA ranks options but does not finalize architecture.",
    )
    mapping_note: str


class GovernanceFinding(_OutputBase):
    """Governance, compliance, security, or data quality concern."""

    finding_id: str
    category: Literal["compliance", "data_quality", "security", "lineage", "audit"]
    title: str
    description: str
    severity: Severity
    evidence_refs: list[str] = Field(default_factory=list)
    recommendation: str
    assumptions: list[str] = Field(default_factory=list)
    blocking_decision_required: bool = False


class GovernanceReviewOutput(_OutputBase):
    """Governance/Data Quality Reviewer output."""

    findings: list[GovernanceFinding]
    summary: str
    blocking_finding_ids: list[str] = Field(default_factory=list)


class SizingCostAssumption(_OutputBase):
    """Sizing and cost assumption for architecture and finance review."""

    assumption_id: str
    title: str
    value: str
    rationale: str
    evidence_refs: list[str] = Field(default_factory=list)
    confidence: ConfidenceLevel
    blocking_decision_required: bool = False


class SizingCostEstimateOutput(_OutputBase):
    """Tool-backed sizing and cost estimator output."""

    assumptions: list[SizingCostAssumption]
    option_sizing_notes: dict[str, list[str]]
    cost_caveats: list[str]
    sizing_risk_level: Severity
    requires_finops_review: bool


class MigrationRisk(_OutputBase):
    """Risk and redesign register item."""

    risk_id: str
    category: Literal[
        "compliance",
        "data_quality",
        "performance",
        "operational",
        "business_continuity",
        "security",
        "schedule",
        "architecture_boundary",
    ]
    title: str
    description: str
    severity: Severity
    likelihood: Literal["High", "Medium", "Low"]
    impact: str
    mitigation: str
    redesign_recommendation: str
    evidence_refs: list[str] = Field(default_factory=list)
    related_rule_ids: list[str] = Field(default_factory=list)
    related_step_ids: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    blocking_decision_required: bool = False


class RiskRedesignRegisterOutput(_OutputBase):
    """Aggregated risk and redesign register."""

    risks: list[MigrationRisk]
    summary: str
    high_severity_count: int = Field(ge=0)
    blocking_risk_ids: list[str] = Field(default_factory=list)


class RecommendedArchitectureInputs(_OutputBase):
    """Clean handoff payload for the Architecture Agent."""

    ranked_target_option_names: list[str]
    architecture_decisions_needed: list[str] = Field(default_factory=list)
    non_functional_constraints: list[str] = Field(default_factory=list)
    data_governance_requirements: list[str] = Field(default_factory=list)
    sizing_assumptions_to_validate: list[str] = Field(default_factory=list)
    out_of_scope_for_ba: list[str] = Field(default_factory=list)


class EvaluatorFinding(_OutputBase):
    """Critic/Evaluator finding."""

    check_name: str
    passed: bool
    message: str
    severity: Literal["error", "warning", "info"]
    target_node: str | None = None


class AcceptanceCriterion(_OutputBase):
    """One explicit criterion used by the critic/evaluator."""

    criterion_id: str
    name: str
    description: str
    passed: bool
    severity_on_fail: Literal["error", "warning", "info"]
    basis: list[str] = Field(default_factory=list)


class EvaluatorOutput(_OutputBase):
    """Critic/Evaluator output before final validation."""

    passed: bool
    findings: list[EvaluatorFinding]
    acceptance_criteria: list[AcceptanceCriterion] = Field(default_factory=list)


class HITLGateOutput(_OutputBase):
    """Conditional human-in-the-loop gate decision."""

    required: bool
    reasons: list[str] = Field(default_factory=list)
    reviewer_roles: list[str] = Field(default_factory=list)


class BriefProvenance(_OutputBase):
    """Audit trail for the final BA artifact."""

    agent_name: str = "business_analysis_agent"
    agent_version: str = "0.1.0"
    run_id: str
    generated_at_utc: datetime
    source_report_id: str
    source_pipeline_id: str


class FutureStateDesignBrief(_OutputBase):
    """Primary Business Analysis & Future-State Agent output."""

    provenance: BriefProvenance
    input_contract: InputContractOutput
    business_rules: BusinessRuleSynthesisOutput
    workload_profile: WorkloadProfileOutput
    pattern_classification: PatternClassificationOutput
    target_options_ranked: TargetOptionsRankedOutput
    governance_review: GovernanceReviewOutput
    sizing_cost_assumptions: SizingCostEstimateOutput
    risk_redesign_register: RiskRedesignRegisterOutput
    open_questions_for_sme: list[str] = Field(default_factory=list)
    recommended_architecture_inputs: RecommendedArchitectureInputs
    evaluator: EvaluatorOutput
    hitl_gate: HITLGateOutput


# Backward-compatible alias for older imports. The new public artifact is
# FutureStateDesignBrief.
BusinessAnalysisReport = FutureStateDesignBrief
