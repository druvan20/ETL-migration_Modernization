"""Artifact writer for Business Analysis Future-State Design Briefs."""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from .context import ArchitectureAgentHandoff
from .schemas.outputs import FutureStateDesignBrief


class FutureStateBriefArtifactRefs(BaseModel):
    """File references created for a persisted Future-State Design Brief."""

    model_config = ConfigDict(extra="forbid")

    json_ref: str
    markdown_ref: str
    architecture_handoff_ref: str | None = None
    hitl_request_ref: str | None = None
    rag_contexts_ref: str | None = None


def default_output_dir() -> Path:
    """Return the package-local output directory for BA artifacts."""

    return Path(__file__).resolve().parent / "out"


def save_future_state_brief(
    brief: FutureStateDesignBrief,
    *,
    output_dir: str | Path | None = None,
    hitl_request_ref: str | None = None,
    retrieved_contexts: dict | None = None,
    retrieval_diagnostics: dict | None = None,
) -> FutureStateBriefArtifactRefs:
    """Persist the brief as JSON and stakeholder-readable Markdown."""

    out_dir = Path(output_dir) if output_dir is not None else default_output_dir()
    out_dir.mkdir(parents=True, exist_ok=True)

    run_id = _safe_stem(brief.provenance.run_id)
    json_path = out_dir / f"{run_id}_future_state_brief.json"
    markdown_path = out_dir / f"{run_id}_future_state_brief.md"
    handoff_path = out_dir / f"{run_id}_architecture_handoff.json"
    rag_contexts_path = out_dir / f"{run_id}_rag_contexts.json"

    json_path.write_text(brief.model_dump_json(indent=2), encoding="utf-8")
    markdown_path.write_text(
        render_future_state_brief_markdown(
            brief,
            retrieved_contexts=retrieved_contexts,
            retrieval_diagnostics=retrieval_diagnostics,
        ),
        encoding="utf-8",
    )
    handoff_path.write_text(
        build_architecture_handoff(
            brief,
            future_state_brief_json_ref=str(json_path),
            future_state_brief_markdown_ref=str(markdown_path),
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )
    if retrieved_contexts:
        import json

        rag_contexts_path.write_text(
            json.dumps(
                {
                    "retrieved_contexts": retrieved_contexts,
                    "retrieval_diagnostics": retrieval_diagnostics or {},
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    return FutureStateBriefArtifactRefs(
        json_ref=str(json_path),
        markdown_ref=str(markdown_path),
        architecture_handoff_ref=str(handoff_path),
        hitl_request_ref=hitl_request_ref,
        rag_contexts_ref=str(rag_contexts_path) if retrieved_contexts else None,
    )


def build_architecture_handoff(
    brief: FutureStateDesignBrief,
    *,
    future_state_brief_json_ref: str,
    future_state_brief_markdown_ref: str,
) -> ArchitectureAgentHandoff:
    """Build the machine-readable payload consumed by Architecture Agent."""

    return ArchitectureAgentHandoff(
        run_id=brief.provenance.run_id,
        pipeline_id=brief.provenance.source_pipeline_id,
        future_state_brief_json_ref=future_state_brief_json_ref,
        future_state_brief_markdown_ref=future_state_brief_markdown_ref,
        ranked_target_options=brief.recommended_architecture_inputs.ranked_target_option_names,
        architecture_decisions_needed=brief.recommended_architecture_inputs.architecture_decisions_needed,
        non_functional_constraints=brief.recommended_architecture_inputs.non_functional_constraints,
        data_governance_requirements=brief.recommended_architecture_inputs.data_governance_requirements,
        sizing_assumptions_to_validate=brief.recommended_architecture_inputs.sizing_assumptions_to_validate,
        hitl_required=brief.hitl_gate.required,
        hitl_reasons=brief.hitl_gate.reasons,
    )


def render_future_state_brief_markdown(
    brief: FutureStateDesignBrief,
    *,
    retrieved_contexts: dict | None = None,
    retrieval_diagnostics: dict | None = None,
) -> str:
    """Render a concise Markdown version for human review."""

    lines: list[str] = [
        f"# Future-State Design Brief - {brief.provenance.source_pipeline_id}",
        "",
        f"**Run ID:** {brief.provenance.run_id}",
        f"**Source Report:** {brief.provenance.source_report_id}",
        f"**Generated:** {brief.provenance.generated_at_utc.isoformat()}",
        "",
        "## Target Options Ranked",
    ]

    for option in brief.target_options_ranked.options:
        lines.extend(
            [
                f"{option.rank}. **{option.option_name}**",
                f"   - Services: {', '.join(option.services)}",
                f"   - Confidence: {option.confidence.value}",
                f"   - Rationale: {option.rationale}",
            ]
        )

    lines.extend(
        [
            "",
            "## Workload Profile",
            f"- Frequency: {brief.workload_profile.frequency}",
            f"- Average daily rows: {brief.workload_profile.average_daily_rows:,}",
            f"- Peak daily rows: {brief.workload_profile.peak_daily_rows:,}",
            f"- SLA minutes: {brief.workload_profile.sla_minutes:g}",
            "",
            "## Business Rules",
        ]
    )
    for rule in brief.business_rules.rules:
        blocker = "Yes" if rule.blocking_decision_required else "No"
        lines.append(f"- **{rule.rule_id}:** {rule.title} | Confidence: {rule.confidence.value} | Blocking: {blocker}")

    lines.extend(["", "## Risk And Redesign Register"])
    for risk in brief.risk_redesign_register.risks:
        blocker = "Yes" if risk.blocking_decision_required else "No"
        lines.append(f"- **{risk.risk_id}:** {risk.title} | Severity: {risk.severity.value} | Blocking: {blocker}")

    lines.extend(["", "## Open Questions For SME"])
    if brief.open_questions_for_sme:
        lines.extend(f"- {question}" for question in brief.open_questions_for_sme)
    else:
        lines.append("- None")

    lines.extend(["", "## Architecture Agent Handoff"])
    lines.append("- Ranked target options: " + ", ".join(brief.recommended_architecture_inputs.ranked_target_option_names))
    for constraint in brief.recommended_architecture_inputs.non_functional_constraints:
        lines.append(f"- Constraint: {constraint}")
    for item in brief.recommended_architecture_inputs.sizing_assumptions_to_validate:
        lines.append(f"- Validate sizing: {item}")

    lines.extend(["", "## HITL Gate"])
    lines.append(f"- Required: {brief.hitl_gate.required}")
    for reason in brief.hitl_gate.reasons:
        lines.append(f"- Reason: {reason}")
    if brief.hitl_gate.reviewer_roles:
        lines.append("- Reviewer roles: " + ", ".join(brief.hitl_gate.reviewer_roles))

    lines.extend(["", "## Critic Acceptance Criteria"])
    for criterion in brief.evaluator.acceptance_criteria:
        status = "PASS" if criterion.passed else "FAIL"
        lines.append(f"- **{criterion.criterion_id} {criterion.name}:** {status}")
        lines.append(f"  - Basis: {', '.join(criterion.basis)}")
        lines.append(f"  - Fail severity: {criterion.severity_on_fail}")
    lines.extend(["", "## Critic Findings"])
    for finding in brief.evaluator.findings:
        status = "PASS" if finding.passed else "FAIL"
        target = f" | Target: {finding.target_node}" if finding.target_node else ""
        lines.append(f"- **{finding.check_name}:** {status} | Severity: {finding.severity}{target}")
        lines.append(f"  - {finding.message}")

    lines.extend(["", "## RAG Context Used"])
    if retrieved_contexts:
        for node_name, contexts in retrieved_contexts.items():
            lines.append(f"### {node_name}")
            diagnostics = (retrieval_diagnostics or {}).get(node_name, {})
            if diagnostics:
                lines.append(
                    "- Retrieval diagnostics: "
                    f"returned={diagnostics.get('returned')}, "
                    f"raw_candidates={diagnostics.get('raw_candidates')}, "
                    f"fallback_used={diagnostics.get('fallback_used')}, "
                    f"min_score={diagnostics.get('min_score')}"
                )
            for context in contexts[:3]:
                title = context.get("title", "Untitled")
                category = context.get("category", "unknown")
                doc_id = context.get("doc_id", "unknown")
                score = context.get("score", 0)
                reason = context.get("retrieval_reason", "unknown")
                lines.append(f"- `{doc_id}` ({category}, score={score}, reason={reason}): {title}")
    else:
        lines.append("- No RAG context was recorded for this run.")

    lines.append("")
    return "\n".join(lines)


def _safe_stem(value: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", value.strip())
    return stem or "future_state_brief"
