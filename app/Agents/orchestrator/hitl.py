from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from app.Agents.orchestrator.config import GateID
from app.mmis_global_state import (
    AgentName,
    DecisionType,
    FeedbackImpact,
    GateRecord,
    GateStatus,
    HITLLogEntry,
    MacroReviewPhase,
    MMISGlobalState,
)


class ReviewArtifact(BaseModel):
    """Artifact that should be shown to a reviewer at a global HITL gate."""

    label: str
    artifact_ref: Optional[str]
    owner: AgentName
    artifact_type: str
    required: bool = True
    description: Optional[str] = None


class ReworkInstruction(BaseModel):
    """Derived reviewer feedback for the agent selected by a REWORK decision."""

    gate_id: str
    decision: DecisionType
    review_phase: Optional[MacroReviewPhase] = None
    feedback_impact: Optional[FeedbackImpact] = None
    target_agent: Optional[AgentName] = None
    reviewer: str
    notes: Optional[str] = None
    amendments: list[dict[str, Any]] = Field(default_factory=list)
    timestamp: str


class FeedbackClassification(BaseModel):
    """Suggested HITL decision metadata derived from reviewer text."""

    suggested_decision_type: DecisionType
    suggested_feedback_impact: FeedbackImpact
    suggested_target_agent: AgentName
    confidence: float
    matched_keywords: list[str] = Field(default_factory=list)
    rationale: str


_CLASSIFICATION_RULES: list[tuple[FeedbackImpact, AgentName, tuple[str, ...]]] = [
    (
        FeedbackImpact.SOURCE_ANALYSIS,
        AgentName.AGENT_1,
        (
            "analysis",
            "analyze",
            "analyse",
            "source",
            "ingestion",
            "lineage",
            "parser",
            "business rule",
            "project is not done",
            "project analysis",
            "missing file",
            "missing assets",
        ),
    ),
    (
        FeedbackImpact.DOCUMENTATION,
        AgentName.AGENT_2,
        (
            "documentation",
            "document",
            "technical spec",
            "functional spec",
            "specification",
            "narrative",
            "readme",
            "metadata sidecar",
            "wrong section",
        ),
    ),
    (
        FeedbackImpact.FUTURE_STATE,
        AgentName.AGENT_3,
        (
            "future state",
            "business analysis",
            "recommendation",
            "target operating",
            "redesign",
            "business design",
        ),
    ),
    (
        FeedbackImpact.ARCHITECTURE,
        AgentName.AGENT_4,
        (
            "architecture",
            "adr",
            "diagram",
            "migration plan",
            "build spec",
            "rollback",
            "validation strategy",
        ),
    ),
    (
        FeedbackImpact.IMPLEMENTATION,
        AgentName.AGENT_5,
        (
            "implementation",
            "pyspark",
            "airflow",
            "dag",
            "terraform",
            "tests",
            "code generation",
        ),
    ),
]


def current_pending_gate(state: MMISGlobalState) -> GateRecord | None:
    """Return the latest pending gate, if one exists."""

    pending = [
        gate
        for gate in state.gates.values()
        if gate.status == GateStatus.PENDING
    ]
    if not pending:
        return None

    return max(
        enumerate(pending),
        key=lambda item: (item[1].created_at or "", item[0]),
    )[1]


def review_artifacts_for_gate(
    state: MMISGlobalState,
    gate_id: GateID | str,
    review_phase: MacroReviewPhase | str | None = None,
) -> list[ReviewArtifact]:
    """Return artifact metadata the frontend should show for a HITL gate."""

    gate = GateID(gate_id)
    phase = _resolve_review_phase(gate, review_phase)
    if gate == GateID.AGENT_4_REVIEW:
        return _agent_4_review_artifacts(state)
    if gate == GateID.MACRO_REVIEW_GATEWAY:
        return _macro_review_artifacts(state, phase)

    artifacts_by_gate = {
        GateID.HUMAN_GATEWAY: [
            ReviewArtifact(
                label="Legacy Analysis Report",
                artifact_ref=state.analysis_report_ref,
                owner=AgentName.AGENT_1,
                artifact_type="analysis_report",
                description="Analyse Code Agent downstream handoff for source analysis, lineage, rules, confidence, and open questions.",
            ),
            ReviewArtifact(
                label="Ingestion Manifest",
                artifact_ref=state.manifest_ref,
                owner=AgentName.AGENT_1,
                artifact_type="manifest",
                description="Analyse Code Agent source inventory and ingestion manifest.",
            ),
            ReviewArtifact(
                label="Technical Specification",
                artifact_ref=state.technical_spec_ref,
                owner=AgentName.AGENT_2,
                artifact_type="technical_spec",
                description="Document Code Agent technical documentation generated from the legacy analysis report.",
            ),
            ReviewArtifact(
                label="Functional Specification",
                artifact_ref=state.functional_spec_ref,
                owner=AgentName.AGENT_2,
                artifact_type="functional_spec",
                description="Document Code Agent functional/business documentation generated from the legacy analysis report.",
            ),
            ReviewArtifact(
                label="Metadata Sidecar",
                artifact_ref=state.metadata_sidecar_ref,
                owner=AgentName.AGENT_2,
                artifact_type="metadata_sidecar",
                description="Document Code Agent structured metadata for review, confidence, and Business Analysis & Future-State Agent readiness.",
            ),
        ],
        GateID.MACRO_GATE_3: [
            ReviewArtifact(
                label="Future-State Brief",
                artifact_ref=state.future_state_brief_ref,
                owner=AgentName.AGENT_3,
                artifact_type="future_state_brief",
                description="Business Analysis & Future-State Agent future-state business analysis output.",
            ),
        ],
        GateID.MACRO_GATE_4: [
            ReviewArtifact(
                label="Architecture Decision Records",
                artifact_ref=state.adrs_ref,
                owner=AgentName.AGENT_4,
                artifact_type="adrs",
                description="Architecture Agent architecture decision records.",
            ),
            ReviewArtifact(
                label="Architecture Diagram",
                artifact_ref=state.architecture_diagram_ref or state.diagram_ref,
                owner=AgentName.AGENT_4,
                artifact_type="architecture_diagram",
                description="Architecture Agent architecture or topology diagram.",
            ),
            ReviewArtifact(
                label="Migration Plan",
                artifact_ref=state.migration_plan_ref,
                owner=AgentName.AGENT_4,
                artifact_type="migration_plan",
                description="Architecture Agent migration, rollback, validation, and cutover plan.",
            ),
            ReviewArtifact(
                label="Build Specification",
                artifact_ref=state.build_spec_ref,
                owner=AgentName.AGENT_4,
                artifact_type="build_spec",
                description="Architecture Agent implementation build spec consumed by ETL Developer Agent.",
            ),
        ],
        GateID.MACRO_GATE_5: [
            ReviewArtifact(
                label="Final Artifacts Manifest",
                artifact_ref=state.final_artifacts_ref,
                owner=AgentName.AGENT_5,
                artifact_type="final_artifacts_manifest",
                description="ETL Developer Agent final manifest for generated code, DAGs, IaC, and tests.",
            ),
        ],
    }
    return artifacts_by_gate[gate]


def allowed_feedback_impacts_for_gate(
    gate_id: GateID | str,
    review_phase: MacroReviewPhase | str | None = None,
) -> list[FeedbackImpact]:
    """Return reviewer feedback categories that make sense for a gate."""

    gate = GateID(gate_id)
    phase = _resolve_review_phase(gate, review_phase)
    if gate == GateID.AGENT_4_REVIEW:
        return [
            FeedbackImpact.SOURCE_ANALYSIS,
            FeedbackImpact.DOCUMENTATION,
            FeedbackImpact.FUTURE_STATE,
            FeedbackImpact.ARCHITECTURE,
        ]
    if gate == GateID.MACRO_REVIEW_GATEWAY:
        return _macro_review_feedback_impacts(phase)

    impacts_by_gate = {
        GateID.HUMAN_GATEWAY: [
            FeedbackImpact.SOURCE_ANALYSIS,
            FeedbackImpact.DOCUMENTATION,
        ],
        GateID.MACRO_GATE_3: [
            FeedbackImpact.SOURCE_ANALYSIS,
            FeedbackImpact.DOCUMENTATION,
            FeedbackImpact.FUTURE_STATE,
        ],
        GateID.MACRO_GATE_4: [
            FeedbackImpact.SOURCE_ANALYSIS,
            FeedbackImpact.DOCUMENTATION,
            FeedbackImpact.FUTURE_STATE,
            FeedbackImpact.ARCHITECTURE,
        ],
        GateID.MACRO_GATE_5: [
            FeedbackImpact.SOURCE_ANALYSIS,
            FeedbackImpact.DOCUMENTATION,
            FeedbackImpact.FUTURE_STATE,
            FeedbackImpact.ARCHITECTURE,
            FeedbackImpact.IMPLEMENTATION,
        ],
    }
    return impacts_by_gate[gate]


def review_scope_for_gate(
    gate_id: GateID | str,
    review_phase: MacroReviewPhase | str | None = None,
) -> list[AgentName]:
    """Return agents whose outputs are in scope for this global gate."""

    gate = GateID(gate_id)
    phase = _resolve_review_phase(gate, review_phase)
    if gate == GateID.AGENT_4_REVIEW:
        return [
            AgentName.AGENT_1,
            AgentName.AGENT_2,
            AgentName.AGENT_3,
            AgentName.AGENT_4,
        ]
    if gate == GateID.MACRO_REVIEW_GATEWAY:
        return _macro_review_scope(phase)

    scope_by_gate = {
        GateID.HUMAN_GATEWAY: [AgentName.AGENT_1, AgentName.AGENT_2],
        GateID.MACRO_GATE_3: [
            AgentName.AGENT_1,
            AgentName.AGENT_2,
            AgentName.AGENT_3,
        ],
        GateID.MACRO_GATE_4: [
            AgentName.AGENT_1,
            AgentName.AGENT_2,
            AgentName.AGENT_3,
            AgentName.AGENT_4,
        ],
        GateID.MACRO_GATE_5: [
            AgentName.AGENT_1,
            AgentName.AGENT_2,
            AgentName.AGENT_3,
            AgentName.AGENT_4,
            AgentName.AGENT_5,
        ],
    }
    return scope_by_gate[gate]


def latest_rework_instruction(
    state: MMISGlobalState,
    target_agent: AgentName | str | None = None,
) -> ReworkInstruction | None:
    """Return the most recent REWORK instruction, optionally for an agent."""

    agent = AgentName(target_agent) if target_agent else None
    for entry in reversed(state.hitl_log):
        if entry.decision != DecisionType.REWORK:
            continue
        if agent and entry.target_agent != agent:
            continue
        return rework_instruction_from_log(entry)
    return None


def rework_instruction_from_log(entry: HITLLogEntry) -> ReworkInstruction:
    return ReworkInstruction(
        gate_id=entry.gate_id,
        decision=entry.decision,
        review_phase=entry.review_phase,
        feedback_impact=entry.feedback_impact,
        target_agent=entry.target_agent,
        reviewer=entry.reviewer,
        notes=entry.notes,
        amendments=entry.amendments,
        timestamp=entry.timestamp,
    )


def classify_reviewer_feedback(
    feedback: str,
    gate_id: GateID | str,
    review_phase: MacroReviewPhase | str | None = None,
) -> FeedbackClassification:
    """Classify reviewer text into a deterministic HITL rework suggestion."""

    text = feedback.strip().lower()
    if not text:
        raise ValueError("feedback is required")

    allowed_impacts = set(allowed_feedback_impacts_for_gate(gate_id, review_phase))
    best_impact: FeedbackImpact | None = None
    best_agent: AgentName | None = None
    best_matches: list[str] = []

    for impact, agent, keywords in _CLASSIFICATION_RULES:
        if impact not in allowed_impacts:
            continue
        matches = [keyword for keyword in keywords if keyword in text]
        if len(matches) > len(best_matches):
            best_impact = impact
            best_agent = agent
            best_matches = matches

    if best_impact is None or best_agent is None:
        best_impact = allowed_feedback_impacts_for_gate(gate_id, review_phase)[-1]
        best_agent = _agent_for_feedback_impact(best_impact)

    confidence = min(0.95, 0.45 + (0.12 * len(best_matches)))
    if not best_matches:
        confidence = 0.35

    return FeedbackClassification(
        suggested_decision_type=DecisionType.REWORK,
        suggested_feedback_impact=best_impact,
        suggested_target_agent=best_agent,
        confidence=round(confidence, 2),
        matched_keywords=best_matches,
        rationale=(
            "Matched reviewer wording to the earliest affected agent."
            if best_matches
            else "No strong keyword match; defaulted to the latest review scope for this gate."
        ),
    )


def _agent_for_feedback_impact(impact: FeedbackImpact) -> AgentName:
    return {
        FeedbackImpact.SOURCE_ANALYSIS: AgentName.AGENT_1,
        FeedbackImpact.DOCUMENTATION: AgentName.AGENT_2,
        FeedbackImpact.FUTURE_STATE: AgentName.AGENT_3,
        FeedbackImpact.ARCHITECTURE: AgentName.AGENT_4,
        FeedbackImpact.IMPLEMENTATION: AgentName.AGENT_5,
    }[impact]


def _resolve_review_phase(
    gate: GateID,
    review_phase: MacroReviewPhase | str | None,
) -> MacroReviewPhase | None:
    if review_phase is not None:
        return MacroReviewPhase(review_phase)
    legacy_phase_by_gate = {
        GateID.MACRO_GATE_3: MacroReviewPhase.FUTURE_STATE,
        GateID.MACRO_GATE_4: MacroReviewPhase.ARCHITECTURE,
        GateID.MACRO_GATE_5: MacroReviewPhase.IMPLEMENTATION,
    }
    return legacy_phase_by_gate.get(gate)


def _macro_review_feedback_impacts(
    review_phase: MacroReviewPhase | None,
) -> list[FeedbackImpact]:
    if review_phase == MacroReviewPhase.FUTURE_STATE:
        return [
            FeedbackImpact.SOURCE_ANALYSIS,
            FeedbackImpact.DOCUMENTATION,
            FeedbackImpact.FUTURE_STATE,
        ]
    if review_phase == MacroReviewPhase.ARCHITECTURE:
        return [
            FeedbackImpact.SOURCE_ANALYSIS,
            FeedbackImpact.DOCUMENTATION,
            FeedbackImpact.FUTURE_STATE,
            FeedbackImpact.ARCHITECTURE,
        ]
    if review_phase == MacroReviewPhase.IMPLEMENTATION:
        return [
            FeedbackImpact.SOURCE_ANALYSIS,
            FeedbackImpact.DOCUMENTATION,
            FeedbackImpact.FUTURE_STATE,
            FeedbackImpact.ARCHITECTURE,
            FeedbackImpact.IMPLEMENTATION,
        ]
    return [
        FeedbackImpact.SOURCE_ANALYSIS,
        FeedbackImpact.DOCUMENTATION,
        FeedbackImpact.FUTURE_STATE,
        FeedbackImpact.ARCHITECTURE,
        FeedbackImpact.IMPLEMENTATION,
    ]


def _macro_review_scope(review_phase: MacroReviewPhase | None) -> list[AgentName]:
    if review_phase == MacroReviewPhase.FUTURE_STATE:
        return [AgentName.AGENT_1, AgentName.AGENT_2, AgentName.AGENT_3]
    if review_phase == MacroReviewPhase.ARCHITECTURE:
        return [
            AgentName.AGENT_1,
            AgentName.AGENT_2,
            AgentName.AGENT_3,
            AgentName.AGENT_4,
        ]
    return [
        AgentName.AGENT_1,
        AgentName.AGENT_2,
        AgentName.AGENT_3,
        AgentName.AGENT_4,
        AgentName.AGENT_5,
    ]



def _agent_4_review_artifacts(state: MMISGlobalState) -> list[ReviewArtifact]:
    gate = state.gates.get(GateID.AGENT_4_REVIEW.value)
    artifacts: list[ReviewArtifact] = []
    if gate is not None:
        for amendment in gate.amendments:
            artifact_ref = amendment.get("artifact_ref")
            if not artifact_ref:
                continue
            artifact_type = str(amendment.get("field_path") or "agent_4_draft")
            label = str(amendment.get("section") or _artifact_label(artifact_type))
            artifacts.append(
                ReviewArtifact(
                    label=label,
                    artifact_ref=str(artifact_ref),
                    owner=AgentName.AGENT_4,
                    artifact_type=artifact_type,
                    description=str(amendment.get("comment") or "Architecture Agent internal draft review artifact."),
                )
            )
    if artifacts:
        return artifacts
    return [
        ReviewArtifact(
            label="Architecture Agent Draft Review Manifest",
            artifact_ref=None,
            owner=AgentName.AGENT_4,
            artifact_type="agent_4_review_manifest",
            description="Architecture Agent draft review package is pending but artifact refs were not captured.",
        )
    ]


def _artifact_label(artifact_type: str) -> str:
    return " ".join(part.capitalize() for part in artifact_type.split("_"))

def _macro_review_artifacts(
    state: MMISGlobalState,
    review_phase: MacroReviewPhase | None,
) -> list[ReviewArtifact]:
    if review_phase == MacroReviewPhase.FUTURE_STATE:
        return [
            ReviewArtifact(
                label="Future-State Brief",
                artifact_ref=state.future_state_brief_ref,
                owner=AgentName.AGENT_3,
                artifact_type="future_state_brief",
                description="Business Analysis & Future-State Agent future-state business analysis output.",
            ),
            ReviewArtifact(
                label="Legacy Analysis Report",
                artifact_ref=state.analysis_report_ref,
                owner=AgentName.AGENT_1,
                artifact_type="analysis_report",
                required=False,
                description="Analyse Code Agent source analysis context used by Business Analysis & Future-State Agent.",
            ),
            ReviewArtifact(
                label="Metadata Sidecar",
                artifact_ref=state.metadata_sidecar_ref,
                owner=AgentName.AGENT_2,
                artifact_type="metadata_sidecar",
                required=False,
                description="Document Code Agent structured metadata used by Business Analysis & Future-State Agent.",
            ),
        ]
    if review_phase == MacroReviewPhase.ARCHITECTURE:
        return [
            ReviewArtifact(
                label="Architecture Decision Records",
                artifact_ref=state.adrs_ref,
                owner=AgentName.AGENT_4,
                artifact_type="adrs",
                description="Architecture Agent architecture decision records.",
            ),
            ReviewArtifact(
                label="Architecture Diagram",
                artifact_ref=state.architecture_diagram_ref or state.diagram_ref,
                owner=AgentName.AGENT_4,
                artifact_type="architecture_diagram",
                description="Architecture Agent architecture or topology diagram.",
            ),
            ReviewArtifact(
                label="Migration Plan",
                artifact_ref=state.migration_plan_ref,
                owner=AgentName.AGENT_4,
                artifact_type="migration_plan",
                description="Architecture Agent migration, rollback, validation, and cutover plan.",
            ),
            ReviewArtifact(
                label="Build Specification",
                artifact_ref=state.build_spec_ref,
                owner=AgentName.AGENT_4,
                artifact_type="build_spec",
                description="Architecture Agent implementation build spec consumed by ETL Developer Agent.",
            ),
            ReviewArtifact(
                label="Future-State Brief",
                artifact_ref=state.future_state_brief_ref,
                owner=AgentName.AGENT_3,
                artifact_type="future_state_brief",
                required=False,
                description="Business Analysis & Future-State Agent future-state context used by Architecture Agent.",
            ),
        ]
    return [
        ReviewArtifact(
            label="Final Artifacts Manifest",
            artifact_ref=state.final_artifacts_ref,
            owner=AgentName.AGENT_5,
            artifact_type="final_artifacts_manifest",
            description="ETL Developer Agent final manifest for generated code, DAGs, IaC, and tests.",
        ),
        ReviewArtifact(
            label="Build Specification",
            artifact_ref=state.build_spec_ref,
            owner=AgentName.AGENT_4,
            artifact_type="build_spec",
            required=False,
            description="Architecture Agent build spec consumed by ETL Developer Agent.",
        ),
        ReviewArtifact(
            label="Migration Plan",
            artifact_ref=state.migration_plan_ref,
            owner=AgentName.AGENT_4,
            artifact_type="migration_plan",
            required=False,
            description="Architecture Agent migration plan used by ETL Developer Agent.",
        ),
    ]
