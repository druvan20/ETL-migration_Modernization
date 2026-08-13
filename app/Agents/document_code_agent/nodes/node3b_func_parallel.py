# filename: nodes/node3b_func_parallel.py

"""Node 3b — Functional Spec parallel LLM (6 calls)."""
from __future__ import annotations

import asyncio
import json
from typing import Any

from ..config import settings
from ..llm.openai_client import get_openai_client
from ..llm.prompts import (
    PROMPT_FUNC_CONSTRAINTS,
    PROMPT_FUNC_DATA_FLOW_NARRATIVE,
    PROMPT_FUNC_DQ_RISKS,
    PROMPT_FUNC_GLOSSARY,
    PROMPT_FUNC_MERMAID,
    PROMPT_FUNC_OWNERSHIP,
    SYSTEM_FUNCTIONAL,
)
from ..nodes.llm_payloads import (
    MAX_BUSINESS_RULES,
    compact_business_rules,
    compact_confidence_scores,
    compact_schema_catalog,
    compact_semantic_findings,
    compact_transformations,
)
from ..observability.tracer import get_tracer
from ..schemas.functional_spec import (
    BusinessConstraint,
    DataFlowNarrative,
    DQRiskSummary,
    GlossaryEntry,
    MermaidDiagram,
    PipelineOwnership,
)
from ..schemas.migration_context import AgentPhaseStatus, MigrationContextState


def _dump(obj: Any) -> str:
    return json.dumps(obj, default=str, indent=2)


# --------------------------------------------------------------------------- #
# Six individual async LLM calls                                              #
# --------------------------------------------------------------------------- #
async def _call_narrative(state: MigrationContextState) -> DataFlowNarrative:
    client = get_openai_client()
    prompt = PROMPT_FUNC_DATA_FLOW_NARRATIVE.format(
        executive_summary_json=_dump(
            state.functional_spec_draft.executive_summary.model_dump()
            if state.functional_spec_draft.executive_summary
            else {}
        ),
        execution_metadata_json=_dump(state.analysis_package.execution_metadata.model_dump()),
        transformation_steps_json=_dump(compact_transformations(state)),
    )
    try:
        raw = await asyncio.to_thread(
            client.call_json,
            "generate_data_flow_narrative",
            SYSTEM_FUNCTIONAL,
            prompt,
            settings.openai_model_heavy,
            0.3,
        )
        return DataFlowNarrative(**raw)
    except Exception as exc:  # noqa: BLE001
        get_tracer().event(
            "llm.fallback",
            function_name="generate_data_flow_narrative",
            reason=type(exc).__name__,
            message=str(exc),
        )
        return _fallback_data_flow_narrative(state)


def _fallback_data_flow_narrative(state: MigrationContextState) -> DataFlowNarrative:
    transformations = compact_transformations(state)
    pipeline_name = (
        state.functional_spec_draft.executive_summary.pipeline_name
        if state.functional_spec_draft.executive_summary
        else state.pipeline_id
    )
    execution = state.analysis_package.execution_metadata
    frequency = getattr(execution, "frequency", None)

    steps: list[str] = []
    for index, step in enumerate(transformations[:12], start=1):
        description = (
            step.get("description")
            or step.get("operation_type")
            or step.get("step_id")
            or "Transformation step from Agent 1 analysis"
        )
        steps.append(f"{index}. {description}")

    if len(transformations) > len(steps):
        steps.append(
            f"{len(transformations) - len(steps)} additional transformation steps are captured in the technical specification and metadata sidecar."
        )

    cadence = f" The reported execution frequency is {frequency}." if frequency else ""
    narrative = (
        f"{pipeline_name} is documented from Agent 1 legacy analysis output. "
        f"The available handoff contains {len(transformations)} transformation step(s), "
        "which are summarized here from source-backed metadata because the detailed "
        "LLM-generated narrative was not valid JSON during this run."
        f"{cadence} Review the technical specification and metadata sidecar for the "
        "complete transformation inventory and lineage details."
    )
    return DataFlowNarrative(narrative=narrative, steps=steps)


async def _call_diagrams(state: MigrationContextState) -> list[MermaidDiagram]:
    client = get_openai_client()
    prompt = PROMPT_FUNC_MERMAID.format(
        dependency_graph_json=_dump(state.analysis_package.dependency_graphs.model_dump())
    )
    try:
        raw = await asyncio.to_thread(
            client.call_json,
            "generate_mermaid_diagrams",
            SYSTEM_FUNCTIONAL,
            prompt,
            settings.openai_model_light,
            0.1,
        )
        return [MermaidDiagram(**d) for d in raw.get("diagrams", [])]
    except Exception as exc:  # noqa: BLE001
        get_tracer().event(
            "llm.fallback",
            function_name="generate_mermaid_diagrams",
            reason=type(exc).__name__,
            message=str(exc),
        )
        return _fallback_diagrams(state)


def _fallback_diagrams(state: MigrationContextState) -> list[MermaidDiagram]:
    graph = state.analysis_package.dependency_graphs
    nodes = list(getattr(graph, "nodes", []) or [])[:12]
    edges = list(getattr(graph, "edges", []) or [])[:16]
    lines = ["flowchart TD"]
    for index, node in enumerate(nodes, start=1):
        node_id = str(getattr(node, "node_id", None) or getattr(node, "id", None) or f"N{index}")
        label = str(getattr(node, "label", None) or getattr(node, "name", None) or node_id)
        lines.append(f"  {node_id}[\"{label}\"]")
    for edge in edges:
        source = str(getattr(edge, "source", None) or getattr(edge, "from_node", None) or "")
        target = str(getattr(edge, "target", None) or getattr(edge, "to_node", None) or "")
        if source and target:
            lines.append(f"  {source} --> {target}")
    if len(lines) == 1:
        lines.append(f"  source[\"{state.pipeline_id}\"] --> target[\"Target migration artifacts\"]")
    return [
        MermaidDiagram(
            diagram_type="flowchart",
            mermaid_source="\n".join(lines),
        )
    ]

async def _call_glossary(state: MigrationContextState) -> list[GlossaryEntry]:
    client = get_openai_client()
    prompt = PROMPT_FUNC_GLOSSARY.format(
        schema_catalog_json=_dump(
            compact_schema_catalog(state)
        ),
        semantic_findings_json=_dump(compact_semantic_findings(state)),
    )
    try:
        raw = await asyncio.to_thread(
            client.call_json,
            "build_business_glossary",
            SYSTEM_FUNCTIONAL,
            prompt,
            settings.openai_model_light,
            0.1,
        )
        return [GlossaryEntry(**g) for g in raw.get("glossary", [])]
    except Exception as exc:  # noqa: BLE001
        get_tracer().event(
            "llm.fallback",
            function_name="build_business_glossary",
            reason=type(exc).__name__,
            message=str(exc),
        )
        return _fallback_glossary(state)


def _fallback_glossary(state: MigrationContextState) -> list[GlossaryEntry]:
    entries: list[GlossaryEntry] = []
    for index, item in enumerate(compact_schema_catalog(state)[:20], start=1):
        term = str(item.get("column") or item.get("field") or item.get("name") or f"source_field_{index}")
        entries.append(
            GlossaryEntry(
                term=term,
                definition="Source-backed field or entity identified by Agent 1; confirm business wording during HITL review.",
                related_columns=[term],
            )
        )
    if not entries:
        entries.append(
            GlossaryEntry(
                term=state.pipeline_id,
                definition="Pipeline documented from Agent 1 analysis; business glossary should be refined during review.",
                related_columns=[],
            )
        )
    return entries

async def _call_constraints(state: MigrationContextState) -> list[BusinessConstraint]:
    client = get_openai_client()
    business_rules = compact_business_rules(state)
    prompt = PROMPT_FUNC_CONSTRAINTS.format(
        business_rules_json=_dump(business_rules)
    )
    try:
        raw = await asyncio.to_thread(
            client.call_json,
            "extract_business_constraints",
            SYSTEM_FUNCTIONAL,
            prompt,
            settings.openai_model_light,
            0.1,
        )
        constraints = [BusinessConstraint(**c) for c in raw.get("constraints", [])]
    except Exception as exc:  # noqa: BLE001
        get_tracer().event(
            "llm.fallback",
            function_name="extract_business_constraints",
            reason=type(exc).__name__,
            message=str(exc),
        )
        constraints = []

    return _complete_constraints_from_rules(constraints, business_rules)


def _complete_constraints_from_rules(
    constraints: list[BusinessConstraint],
    business_rules: list[dict[str, Any]],
) -> list[BusinessConstraint]:
    covered = {c.business_rule_id for c in constraints if c.business_rule_id}

    for idx, rule in enumerate(business_rules[:MAX_BUSINESS_RULES], start=1):
        rule_id = rule.get("rule_id")
        if not rule_id or rule_id in covered:
            continue
        constraints.append(
            BusinessConstraint(
                constraint_id=f"BC-AUTO-{idx:03d}",
                business_rule_id=rule_id,
                description=rule.get("description") or "Business rule from Agent 1.",
                origin=rule.get("extraction_method"),
                origin_source_ref=rule.get("source_ref"),
                migration_note=(
                    "Preserve or redesign this rule in the target platform; "
                    "requires HITL review before final target behaviour."
                    if rule.get("flagged_for_review") or rule.get("confidence") == "Low"
                    else "Preserve this source-backed rule in the target platform."
                ),
                priority="High" if rule.get("flagged_for_review") else "Medium",
                evidence_status="source_backed" if rule.get("source_ref") else "unknown",
            )
        )
        covered.add(rule_id)

    return constraints

async def _call_dq_risks(state: MigrationContextState) -> DQRiskSummary:
    client = get_openai_client()
    issues = [i.model_dump() for i in state.technical_spec_draft.dq_issues]
    prompt = PROMPT_FUNC_DQ_RISKS.format(
        dq_issues_json=_dump(issues)
    )
    try:
        raw = await asyncio.to_thread(
            client.call_json,
            "summarise_dq_risks",
            SYSTEM_FUNCTIONAL,
            prompt,
            settings.openai_model_heavy,
            0.3,
        )
        return DQRiskSummary(**raw)
    except Exception as exc:  # noqa: BLE001
        get_tracer().event(
            "llm.fallback",
            function_name="summarise_dq_risks",
            reason=type(exc).__name__,
            message=str(exc),
        )
        return _fallback_dq_risks(issues)


def _fallback_dq_risks(issues: list[dict[str, Any]]) -> DQRiskSummary:
    risks = [str(item.get("description") or item.get("issue") or item) for item in issues[:12]]
    if not risks:
        risks = ["No explicit DQ risks were generated by the technical draft; validate source quality assumptions during HITL review."]
    return DQRiskSummary(
        risks=risks,
        narrative="Data-quality risks are summarized from source-backed technical draft metadata because the LLM DQ summary was unavailable during this run.",
    )

async def _call_ownership(state: MigrationContextState) -> PipelineOwnership:
    client = get_openai_client()
    prompt = PROMPT_FUNC_OWNERSHIP.format(
        schema_catalog_json=_dump(
            compact_schema_catalog(state)
        ),
        semantic_findings_json=_dump(compact_semantic_findings(state)),
        confidence_scores_json=_dump(compact_confidence_scores(state)),
    )
    try:
        raw = await asyncio.to_thread(
            client.call_json,
            "infer_pipeline_ownership",
            SYSTEM_FUNCTIONAL,
            prompt,
            settings.openai_model_heavy,
            0.3,
        )
        return PipelineOwnership(**raw)
    except Exception as exc:  # noqa: BLE001
        get_tracer().event(
            "llm.fallback",
            function_name="infer_pipeline_ownership",
            reason=type(exc).__name__,
            message=str(exc),
        )
        return _fallback_ownership(state)


def _fallback_ownership(state: MigrationContextState) -> PipelineOwnership:
    return PipelineOwnership(
        domain=state.pipeline_id,
        consumers=[],
        compliance_context=[
            "Ownership and compliance context inferred from source analysis should be confirmed during HITL review."
        ],
        inferred_owner=None,
    )

_TASK_REGISTRY = {
    "data_flow_narrative": _call_narrative,
    "diagrams": _call_diagrams,
    "glossary": _call_glossary,
    "constraints": _call_constraints,
    "dq_risk_summary": _call_dq_risks,
    "ownership": _call_ownership,
}


async def _run_parallel(state: MigrationContextState, targets: set[str]) -> dict[str, Any]:
    keys = [k for k in _TASK_REGISTRY if k in targets]
    coros = [_TASK_REGISTRY[k](state) for k in keys]
    results = await asyncio.gather(*coros)
    return dict(zip(keys, results))


def node3b_func_parallel(state: MigrationContextState) -> MigrationContextState:
    tracer = get_tracer(run_id=state.run_id, pipeline_id=state.pipeline_id)
    state.agent_phase_status = AgentPhaseStatus.BUILDING_FUNC_SPEC

    patch_fields = {
        t.split(":", 1)[1] for t in state.patch_targets if t.startswith("node3b:")
    }
    targets = patch_fields or set(_TASK_REGISTRY.keys())

    with tracer.span("node3b.func_parallel", targets=list(targets)):
        results = asyncio.run(_run_parallel(state, targets))

    fsd = state.functional_spec_draft
    if "data_flow_narrative" in results:
        fsd.data_flow_narrative = results["data_flow_narrative"]
    if "diagrams" in results:
        fsd.diagrams = results["diagrams"]
    if "glossary" in results:
        fsd.glossary = results["glossary"]
    if "constraints" in results:
        fsd.constraints = results["constraints"]
    if "dq_risk_summary" in results:
        fsd.dq_risk_summary = results["dq_risk_summary"]
    if "ownership" in results:
        fsd.ownership = results["ownership"]
    state.functional_spec_draft = fsd

    state.patch_targets = [t for t in state.patch_targets if not t.startswith("node3b:")]
    state.token_usage_total = get_openai_client().token_meter.totals

    state.checkpoint(settings.checkpoint_dir, "node3b_done")
    return state
