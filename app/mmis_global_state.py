from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class RunStatus(str, Enum):
    INITIALISED = "INITIALISED"
    INGESTING = "INGESTING"
    ANALYSING = "ANALYSING"
    DOCUMENTING = "DOCUMENTING"
    PENDING_REVIEW = "PENDING_REVIEW"
    DESIGNING = "DESIGNING"
    PLANNING = "PLANNING"
    GENERATING = "GENERATING"
    BLOCKED = "BLOCKED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ExecutionMode(str, Enum):
    DEV = "dev"
    TEST = "test"
    PROD = "prod"


class AgentName(str, Enum):
    INGESTION = "ingestion"
    AGENT_1 = "agent_1"
    AGENT_2 = "agent_2"
    AGENT_3 = "agent_3"
    AGENT_4 = "agent_4"
    AGENT_5 = "agent_5"
    COMPLETED = "completed"
    FAILED = "failed"


class GateStatus(str, Enum):
    NOT_STARTED = "NOT_STARTED"
    PENDING = "PENDING"
    PASSED = "PASSED"
    REWORK_REQUESTED = "REWORK_REQUESTED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"


class DecisionType(str, Enum):
    APPROVE = "APPROVE"
    REWORK = "REWORK"
    REJECT = "REJECT"
    ESCALATE = "ESCALATE"


class FeedbackImpact(str, Enum):
    SOURCE_ANALYSIS = "SOURCE_ANALYSIS"
    DOCUMENTATION = "DOCUMENTATION"
    FUTURE_STATE = "FUTURE_STATE"
    ARCHITECTURE = "ARCHITECTURE"
    IMPLEMENTATION = "IMPLEMENTATION"


class MacroReviewPhase(str, Enum):
    FUTURE_STATE = "FUTURE_STATE"
    ARCHITECTURE = "ARCHITECTURE"
    IMPLEMENTATION = "IMPLEMENTATION"


class OpenQuestionStatus(str, Enum):
    OPEN = "OPEN"
    ANSWERED = "ANSWERED"
    DISMISSED = "DISMISSED"


class GateRecord(BaseModel):
    """Global HITL gate state owned by the orchestrator."""

    gate_id: str
    status: GateStatus = GateStatus.NOT_STARTED
    reviewer: Optional[str] = None
    decision: Optional[DecisionType] = None
    review_phase: Optional[MacroReviewPhase] = None
    feedback_impact: Optional[FeedbackImpact] = None
    target_agent: Optional[AgentName] = None
    notes: Optional[str] = None
    amendments: list[dict[str, Any]] = Field(default_factory=list)
    created_at: Optional[str] = None
    resolved_at: Optional[str] = None


class HITLLogEntry(BaseModel):
    """Append-only record of a human review action."""

    gate_id: str
    reviewer: str
    decision: DecisionType
    review_phase: Optional[MacroReviewPhase] = None
    feedback_impact: Optional[FeedbackImpact] = None
    target_agent: Optional[AgentName] = None
    notes: Optional[str] = None
    amendments: list[dict[str, Any]] = Field(default_factory=list)
    timestamp: str


class PipelineRunEvent(BaseModel):
    """Append-only record of orchestrator and agent execution."""

    node_name: str
    status: str
    timestamp: str
    trigger: str = "orchestrator"
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorRecord(BaseModel):
    """Structured failure captured by the orchestrator."""

    error_type: str
    message: str
    node_name: Optional[str] = None
    recoverable: bool = False
    timestamp: Optional[str] = None
    details: dict[str, Any] = Field(default_factory=dict)


class OpenQuestionRecord(BaseModel):
    """Reviewer-facing question extracted from agent artifacts."""

    question_id: str
    question: str
    source_agent: AgentName
    status: OpenQuestionStatus = OpenQuestionStatus.OPEN
    artifact_ref: Optional[str] = None
    section: Optional[str] = None
    review_phase: Optional[MacroReviewPhase] = None
    reviewer_roles: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    blocking: bool = False
    answer: Optional[str] = None
    answered_by: Optional[str] = None
    answered_at: Optional[str] = None
    notes: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class MMISGlobalState(BaseModel):
    """Lightweight global control state passed through the orchestrator.

    Large agent outputs live in the workspace. This state keeps only routing
    data, audit data, config, and artifact references.
    """

    # Identity
    run_id: str
    thread_id: Optional[str] = None

    # Execution control
    status: RunStatus = RunStatus.INITIALISED
    mode: ExecutionMode = ExecutionMode.DEV
    entry_agent: AgentName = AgentName.AGENT_1
    stop_after_agent: Optional[AgentName] = None

    # Workspace and user-provided config
    workspace_path: Optional[str] = None
    target_config: dict[str, Any] = Field(default_factory=dict)

    # Phoenix/OpenTelemetry trace handles and correlation metadata
    trace_context: dict[str, Any] = Field(default_factory=dict)

    # HITL and audit state
    human_reviewer_pool: list[dict[str, Any]] = Field(default_factory=list)
    gates: dict[str, GateRecord] = Field(default_factory=dict)
    hitl_log: list[HITLLogEntry] = Field(default_factory=list)
    current_review_phase: Optional[MacroReviewPhase] = None
    rework_instruction: Optional[dict[str, Any]] = None
    open_questions: list[OpenQuestionRecord] = Field(default_factory=list)
    pipeline_run_history: list[PipelineRunEvent] = Field(default_factory=list)
    errors: list[ErrorRecord] = Field(default_factory=list)

    # Artifact pointers filled progressively as agents run.
    manifest_ref: Optional[str] = None
    analysis_report_ref: Optional[str] = None
    analysis_markdown_ref: Optional[str] = None
    technical_spec_ref: Optional[str] = None
    functional_spec_ref: Optional[str] = None
    metadata_sidecar_ref: Optional[str] = None
    future_state_brief_ref: Optional[str] = None
    adrs_ref: Optional[str] = None
    architecture_diagram_ref: Optional[str] = None
    diagram_ref: Optional[str] = None
    migration_plan_ref: Optional[str] = None
    build_spec_ref: Optional[str] = None
    final_artifacts_ref: Optional[str] = None

    # Temporary compatibility field for the earlier combined Agent 2 artifact.
    tech_function_spec_ref: Optional[str] = None
