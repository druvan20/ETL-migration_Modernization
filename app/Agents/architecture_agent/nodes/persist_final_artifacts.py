"""Persist approved final Agent 4 artifacts."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.state import Agent4State, FinalOutputPaths
from app.Agents.architecture_agent.tools.fs_tools import write_artifact
from app.Agents.architecture_agent.tools.future_state import selected_target_platform
from app.Agents.architecture_agent.tools.json_validator import (
    validate_blueprint,
    validate_build_spec,
)
from app.Agents.architecture_agent.tools.mermaid_validator import validate_mermaid

logger = get_logger(__name__)


def _require_approved(state: Agent4State) -> None:
    if state.get("hitl_decision") != "approved":
        raise ValueError("Final artifact persistence requires approved HITL decision.")


def _require_final_inputs(state: Agent4State) -> None:
    required_keys = (
        "blueprint",
        "migration_plan_md",
        "build_spec",
        "diagrams_mermaid",
    )
    missing = [key for key in required_keys if not state.get(key)]
    if missing:
        raise ValueError(
            "Cannot persist final artifacts; missing state keys: "
            f"{', '.join(missing)}."
        )


def _artifact_manifest(
    state: Agent4State,
    output_paths: FinalOutputPaths,
    blueprint_path: Path,
) -> dict[str, Any]:
    return {
        "artifact_type": "agent_4_final_artifacts_manifest",
        "run_id": state["run_id"],
        "gate_id": state.get("gate_id"),
        "status": "approved",
        "created_at": datetime.now(UTC).isoformat(),
        "review_iteration": state.get("review_iteration", 0),
        "approved_by": state.get("hitl_reviewer"),
        "final_artifacts": {
            "migration_blueprint_ref": str(blueprint_path),
            **output_paths,
        },
        "draft_artifacts": {
            "draft_plan_path": state.get("draft_plan_path"),
            "draft_review_manifest_path": state.get("draft_review_manifest_path"),
        },
        "source_artifacts": {
            "manifest_ref": state.get("manifest_ref"),
            "analysis_report_ref": state.get("analysis_report_ref"),
            "technical_spec_ref": state.get("technical_spec_ref"),
            "functional_spec_ref": state.get("functional_spec_ref"),
            "tech_function_spec_ref": state.get("tech_function_spec_ref"),
            "future_state_brief_ref": state.get("future_state_brief_ref"),
        },
    }


def _adrs_markdown(state: Agent4State, output_paths: FinalOutputPaths) -> str:
    blueprint = state.get("blueprint", {})
    phases = blueprint.get("phases", {}) if isinstance(blueprint, dict) else {}
    assignments = (
        blueprint.get("job_phase_assignments", []) if isinstance(blueprint, dict) else []
    )
    target_platform = selected_target_platform(state.get("future_state_brief"))
    manifest = state.get("manifest", {})
    pipelines = manifest.get("pipelines", []) if isinstance(manifest, dict) else []
    pipeline_ids = [
        str(pipeline.get("pipeline_id"))
        for pipeline in pipelines
        if isinstance(pipeline, dict) and pipeline.get("pipeline_id")
    ]
    pipeline_scope = ", ".join(f"`{pipeline_id}`" for pipeline_id in pipeline_ids)
    if not pipeline_scope:
        pipeline_scope = "the scoped legacy pipelines"
    workload_count = len(assignments)
    workload_text = (
        f"{workload_count} scoped workload"
        if workload_count == 1
        else f"{workload_count} scoped workloads"
    )
    future_state_brief = state.get("future_state_brief")
    migration_risks = []
    if isinstance(future_state_brief, dict) and isinstance(
        future_state_brief.get("migration_risks"),
        list,
    ):
        for risk in future_state_brief["migration_risks"][:5]:
            if isinstance(risk, dict):
                migration_risks.append(str(risk.get("description") or risk))
            else:
                migration_risks.append(str(risk))
    risk_text = (
        "; ".join(migration_risks)
        if migration_risks
        else "source-backed reconciliation, governance, performance, and cutover risks"
    )

    lines = [
        "# Agent 4 Architecture Decision Records",
        "",
        f"- Run ID: `{state['run_id']}`",
        f"- Status: `{state.get('hitl_decision', 'unknown')}`",
        f"- Target platform: `{target_platform}`",
        "",
        "## ADR-001: Select The Target Migration Platform",
        "",
        f"Decision: Migrate {pipeline_scope} toward `{target_platform}` as the target architecture direction.",
        "",
        "Rationale: The selected direction aligns the migration with Agent 3 future-state guidance, historical backfill requirements, managed orchestration, analytical serving, and governed data processing.",
        "",
        "Consequences:",
        "- Agent 5 implementation should generate target assets for the selected platform direction unless HITL/SME approval changes the platform decision.",
        "- Runtime, orchestration, storage, governance, and reconciliation controls must remain consistent with this target direction.",
        "",
        "## ADR-002: Use A Four-Phase Migration Execution Model",
        "",
        "Decision: Execute the migration through foundation, pipeline migration, validation, and cutover phases.",
        "",
    ]
    if phases:
        lines.append("Phase map:")
        for phase_key, phase in phases.items():
            if isinstance(phase, dict):
                lines.append(f"- `{phase_key}`: {phase.get('name', phase_key)}")
        lines.append("")

    lines.extend(
        [
            "Rationale: Separating foundation, migration, validation, and cutover work keeps platform setup, workflow redesign, reconciliation, and consumer transition controls independently reviewable.",
            "",
            "Consequences:",
            "- Foundation controls must be ready before workflow migration.",
            "- Cutover is blocked until validation evidence, SME approvals, rollback readiness, and operational handoff are complete.",
            "",
            "## ADR-003: Redesign Legacy Workloads Instead Of Directly Translating Them",
            "",
            f"Decision: Rebuild {workload_text} as explicit target-platform transformations rather than a mechanical one-to-one translation.",
            "",
            "Rationale: Legacy workload behavior can include implicit joins, filters, routing, bad-record handling, aggregation semantics, ordering, ranking, task/session behavior, and dependency assumptions. These must become observable, testable target controls.",
            "",
            "Consequences:",
            "- Join drops, duplicate keys, parser rejects, route defaults, filtered records, and ranking/order behavior must be captured in reconciliation evidence.",
            "- Agent 5 must not silently normalize source-backed output names, datatypes, parser settings, or business predicates.",
            "",
            "## ADR-004: Preserve Source-Backed Parser, Datatype, And Lineage Contracts",
            "",
            "Decision: Treat source-backed parser controls, datatype metadata, transformation-step IDs, lineage evidence, and declared output contracts as implementation constraints.",
            "",
            "Rationale: Parser settings, numeric precision, null-marker handling, output naming, and transformation lineage directly affect reconciliation and downstream compatibility.",
            "",
            "Consequences:",
            "- Known source-backed values must not be replaced with `HITL_REQUIRED`.",
            "- `HITL_REQUIRED` is reserved for SME-dependent decisions such as join intent, duplicate/cardinality handling, aggregation grain, and validation thresholds.",
            "",
            "## ADR-005: Govern Customer-Level And Financial Data Across All Zones",
            "",
            "Decision: Apply PII governance, least-privilege access, masking, audit logging, and lineage controls across landing, staging, curated, rejection, and reconciliation zones.",
            "",
            "Rationale: The migration may process direct identifiers, quasi-identifiers, sensitive business attributes, operational metadata, rejected records, and reconciliation evidence identified by upstream analysis and specifications.",
            "",
            "Consequences:",
            "- Any output, exception table, log, or reconciliation artifact containing sensitive or regulated fields requires restricted access.",
            "- Reject, unmatched, audit, and reconciliation records must be governed because they can contain source payloads or sensitive metadata.",
            "",
            "## ADR-006: Use Validation Gates Before Consumer Cutover",
            "",
            "Decision: Block production cutover until reconciliation, deterministic rerun checks, PII validation, SLA/backfill validation, and required SME approvals are complete.",
            "",
            f"Rationale: Agent 3 identified migration-critical risks including {risk_text}.",
            "",
            "Consequences:",
            "- Scoped outputs must pass row-count, aggregate, rejected-record, duplicate-key, lineage, ordering/repeatability, governance, and performance checks before production promotion.",
            "- Legacy fallback must remain available until downstream acceptance and rollback-window closure.",
        ]
    )

    if assignments:
        lines.extend(["", "## Covered Workloads", ""])
        for assignment in assignments:
            if not isinstance(assignment, dict):
                continue
            lines.append(
                "- "
                f"`{assignment.get('pipeline_id', 'unknown')}` / "
                f"`{assignment.get('job_id', 'unknown')}` -> "
                f"`{assignment.get('phase', 'unknown')}`"
            )

    lines.extend(["", "## Handoff Artifact References", ""])
    for key, value in output_paths.items():
        lines.append(f"- `{key}`: `{value}`")

    return "\n".join(lines).strip() + "\n"


def persist_final_artifacts(state: Agent4State) -> Agent4State:
    """Persist final approved artifacts and return final output refs."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "persist_final_artifacts"}
    with log_context(run_id=run_id, node="persist_final_artifacts"):
        logger.info("Starting persist_final_artifacts node.", extra=log_extra)
        _require_approved(state)
        _require_final_inputs(state)

        artifact_dir = Path(state["artifact_dir"])
        final_artifact_dir = artifact_dir / "final"
        blueprint_path = final_artifact_dir / "migration_blueprint.json"
        adrs_path = final_artifact_dir / "architecture_decision_records.md"
        migration_plan_path = final_artifact_dir / "migration_plan.md"
        build_spec_path = final_artifact_dir / "build_spec.json"
        architecture_diagram_path = final_artifact_dir / "architecture_diagram.mmd"
        diagrams_path = final_artifact_dir / "diagrams.json"
        final_manifest_path = final_artifact_dir / "final_artifacts_manifest.json"

        blueprint = dict(validate_blueprint(state["blueprint"]))
        build_spec = dict(validate_build_spec(state["build_spec"]))
        diagrams = {
            key: validate_mermaid(diagram)
            for key, diagram in state["diagrams_mermaid"].items()
        }
        architecture_diagram = diagrams.get("architecture_overview")
        if not architecture_diagram:
            raise ValueError(
                "Cannot persist final architecture diagram; "
                "diagrams_mermaid.architecture_overview is missing."
            )

        output_paths: FinalOutputPaths = {
            "adrs_ref": str(adrs_path),
            "migration_plan_ref": str(migration_plan_path),
            "build_spec_ref": str(build_spec_path),
            "architecture_diagram_ref": str(architecture_diagram_path),
            "diagram_ref": str(diagrams_path),
            "final_artifacts_ref": str(final_manifest_path),
        }
        source_refs = dict(build_spec.get("source_refs") or {})
        source_refs.update(output_paths)
        source_refs["migration_blueprint_ref"] = str(blueprint_path)
        build_spec["source_refs"] = source_refs

        write_artifact(blueprint_path, blueprint)
        write_artifact(adrs_path, _adrs_markdown(state, output_paths))
        write_artifact(migration_plan_path, state["migration_plan_md"])
        write_artifact(build_spec_path, build_spec)
        write_artifact(architecture_diagram_path, architecture_diagram)
        write_artifact(diagrams_path, diagrams)
        write_artifact(
            final_manifest_path,
            _artifact_manifest(state, output_paths, blueprint_path),
        )

        logger.info(
            "Completed persist_final_artifacts node: %s.",
            final_manifest_path,
            extra=log_extra,
        )
        return {
            "blueprint_path": str(blueprint_path),
            "final_artifact_dir": str(final_artifact_dir),
            "adrs_path": str(adrs_path),
            "build_spec_path": str(build_spec_path),
            "architecture_diagram_path": str(architecture_diagram_path),
            "diagrams_path": str(diagrams_path),
            "final_artifacts_manifest_path": str(final_manifest_path),
            "output_paths": output_paths,
        }
