"""Pre-HITL critique loop for Agent 4 draft plans."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from app.Agents.architecture_agent.logging_utils import get_logger, log_context
from app.Agents.architecture_agent.state import Agent4State, ReviewSection
from app.Agents.architecture_agent.tools.llm_client import invoke_llm
from app.Agents.architecture_agent.tools.llm_model_config import (
    get_llm_task_config,
    record_llm_task_config,
)
from app.Agents.architecture_agent.tools.llm_prompting import (
    build_prompt,
    json_block,
    markdown_block,
)
from app.Agents.architecture_agent.tools.prompt_loader import load_prompt
from app.Agents.architecture_agent.tools.future_state import selected_target_platform

logger = get_logger(__name__)

ALLOWED_CRITIQUE_SECTIONS: tuple[ReviewSection, ...] = (
    "phased_plan",
    "env_topology",
    "implementation_readiness",
    "diagrams",
    "safety",
)

CRITIQUE_SCHEMA: dict[str, Any] = {
    "name": "agent4_critique_review",
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "decision": {"type": "string", "enum": ["approved", "rejected"]},
            "comments": {"type": "string"},
            "affected_sections": {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": list(ALLOWED_CRITIQUE_SECTIONS),
                },
            },
            "evidence": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "source": {"type": "string"},
                        "expected_value": {"type": "string"},
                        "observed_issue": {"type": "string"},
                    },
                    "required": ["source", "expected_value", "observed_issue"],
                },
            },
        },
        "required": ["decision", "comments", "affected_sections", "evidence"],
    },
}

TYPE_NOTE_RE = re.compile(r"Column datatype metadata indicates (?P<datatype>[^.]+)\.")
PARSER_NOTE_RE = re.compile(
    r"Flat-file parsing uses delimiter (?P<delimiter>.+?), "
    r"quote character (?P<quote>[^,]+), and row delimiter (?P<row_delimiter>[^.]+)\."
)
SKIP_NOTE_RE = re.compile(r"Flat-file ingestion skips (?P<skip_count>\d+) rows?")


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _dq_issues(state: Agent4State) -> list[dict[str, Any]]:
    canonical_inputs = state.get("canonical_inputs")
    if isinstance(canonical_inputs, dict):
        canonical_issues = [
            issue
            for issue in _as_list(canonical_inputs.get("dq_issues"))
            if isinstance(issue, dict)
        ]
        if canonical_issues:
            return canonical_issues
    technical_spec = state.get("technical_spec")
    if not isinstance(technical_spec, dict):
        return []
    return [
        issue
        for issue in _as_list(technical_spec.get("known_data_quality_issues"))
        if isinstance(issue, dict)
    ]


def _implementation_text(state: Agent4State) -> str:
    return state.get("implementation_readiness_md") or state.get("migration_plan_md", "")


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).lower()


def _contains_datatype(text: str, datatype: str) -> bool:
    normalized = _normalize(text)
    compact = normalized.replace(" ", "")
    target = datatype.lower().replace(" ", "")
    return target in compact


def _location_near_value(text: str, location: str, value: str, window: int = 500) -> bool:
    normalized = _normalize(text)
    location_key = location.lower()
    value_key = value.lower()
    start = 0
    while True:
        index = normalized.find(location_key, start)
        if index < 0:
            return False
        if value_key in normalized[index : index + window]:
            return True
        start = index + len(location_key)


def _critical_transformation_step_ids(state: Agent4State) -> list[str]:
    canonical_inputs = state.get("canonical_inputs")
    steps = None
    if isinstance(canonical_inputs, dict):
        steps = canonical_inputs.get("transformation_step_catalog")
    if not isinstance(steps, list):
        technical_spec = state.get("technical_spec")
        if not isinstance(technical_spec, dict):
            return []
        steps = technical_spec.get("transformation_step_catalog")
    if not isinstance(steps, list):
        return []

    critical_terms = (
        "aggregation",
        "aggregate",
        "sum(",
        "max(",
        "min(",
        "join",
        "filter",
        "router",
        "route",
        "rank",
        "sort",
    )
    step_ids: list[str] = []
    for step in steps:
        if not isinstance(step, dict):
            continue
        step_id = str(
            step.get("step")
            or step.get("step_id")
            or step.get("id")
            or ""
        ).strip()
        if not step_id:
            continue
        step_text = " ".join(
            str(step.get(key, ""))
            for key in (
                "operation",
                "operation_type",
                "joins",
                "join",
                "filters",
                "filter",
                "aggregations",
                "aggregation",
                "description",
                "pseudocode",
                "code",
            )
        ).lower()
        if any(term in step_text for term in critical_terms):
            step_ids.append(step_id)

    return list(dict.fromkeys(step_ids))[:20]


def _canonical_count(state: Agent4State, key: str) -> int:
    canonical_inputs = state.get("canonical_inputs")
    if not isinstance(canonical_inputs, dict):
        return 0
    value = canonical_inputs.get(key)
    return len(value) if isinstance(value, list) else 0


def _manifest_job_ids(state: Agent4State) -> set[str]:
    job_ids: set[str] = set()
    manifest = state.get("manifest")
    if not isinstance(manifest, dict):
        return job_ids
    for pipeline in manifest.get("pipelines", []):
        if not isinstance(pipeline, dict):
            continue
        for job in pipeline.get("jobs", []):
            if isinstance(job, dict) and job.get("job_id"):
                job_ids.add(str(job["job_id"]))
    return job_ids


def _blueprint_job_ids(state: Agent4State) -> set[str]:
    job_ids: set[str] = set()
    blueprint = state.get("blueprint")
    if not isinstance(blueprint, dict):
        return job_ids
    for assignment in blueprint.get("job_phase_assignments", []):
        if isinstance(assignment, dict) and assignment.get("job_id"):
            job_ids.add(str(assignment["job_id"]))
    return job_ids


def _deterministic_findings(state: Agent4State) -> list[str]:
    text = _implementation_text(state)
    normalized = _normalize(text)
    draft_normalized = _normalize(state.get("migration_plan_md", ""))
    findings: list[str] = []

    if "source_backed_full_spec_value_required" in normalized:
        findings.append(
            "Implementation readiness still contains SOURCE_BACKED_FULL_SPEC_VALUE_REQUIRED."
        )

    if draft_normalized.count("## environment topology") > 1:
        findings.append("Draft contains duplicate top-level Environment Topology headings.")

    for issue in _dq_issues(state):
        issue_id = str(issue.get("id", "unknown"))
        location = str(issue.get("location") or "")
        description = str(issue.get("description") or "")
        parser_match = PARSER_NOTE_RE.search(description)
        if parser_match:
            quote = parser_match.group("quote").strip()
            row_delimiter = parser_match.group("row_delimiter").strip()
            if location and not _location_near_value(text, location, quote):
                findings.append(
                    f"{issue_id} for {location} requires quote character {quote}."
                )
            if location and not _location_near_value(text, location, row_delimiter):
                findings.append(
                    f"{issue_id} for {location} requires row delimiter {row_delimiter}."
                )

        skip_match = SKIP_NOTE_RE.search(description)
        if skip_match:
            skip_count = skip_match.group("skip_count")
            if location and not _location_near_value(text, location, skip_count):
                findings.append(f"{issue_id} for {location} requires skip count {skip_count}.")

        type_match = TYPE_NOTE_RE.search(description)
        if type_match:
            datatype = type_match.group("datatype").strip()
            if not _contains_datatype(text, datatype):
                findings.append(f"{issue_id} for {location} requires legacy datatype {datatype}.")

    readiness = state.get("implementation_readiness_md", "")
    readiness_normalized = _normalize(readiness)
    traceability_count = _canonical_count(state, "traceability_matrix")
    if traceability_count > 0 and "no structured traceability records were available" in readiness_normalized:
        findings.append(
            "Canonical traceability has "
            f"{traceability_count} rows, but implementation readiness says no traceability was available."
        )
    transformation_count = _canonical_count(state, "transformation_step_catalog")
    if transformation_count > 0 and "no transformation step catalog was available" in readiness_normalized:
        findings.append(
            "Canonical transformation_step_catalog has "
            f"{transformation_count} rows, but implementation readiness says no catalog was available."
        )
    constraint_count = _canonical_count(state, "business_constraints")
    if constraint_count > 0 and "no structured business-rule decisions were available" in readiness_normalized:
        findings.append(
            "Canonical business_constraints has "
            f"{constraint_count} rows, but implementation readiness says no business-rule decisions were available."
        )

    if _manifest_job_ids(state) and any(
        job_id.startswith("manifest_job_ordinal") for job_id in _blueprint_job_ids(state)
    ):
        findings.append(
            "Manifest contains real job IDs, but the blueprint uses manifest_job_ordinal placeholders."
        )

    for step_id in _critical_transformation_step_ids(state):
        if step_id not in readiness:
            findings.append(
                "Implementation readiness must explicitly cite migration-critical "
                f"transformation step {step_id}."
            )

    return findings


def _llm_critique(state: Agent4State, deterministic_findings: list[str]) -> dict[str, Any]:
    config = get_llm_task_config("critique_review")
    prompt = build_prompt(
        load_prompt("critique_review"),
        [
            markdown_block(
                "Implementation Readiness Fragment For Source-Backed Review",
                state.get("implementation_readiness_md", ""),
                70000,
            ),
            markdown_block("Draft Migration Plan Overview", state.get("migration_plan_md", ""), 18000),
            markdown_block(
                "Deterministic Source-Backed Findings",
                "\n".join(f"- {finding}" for finding in deterministic_findings)
                or "- No deterministic findings.",
            ),
            json_block("Technical Specification", state.get("technical_spec"), 16000),
            json_block("Functional Specification", state.get("functional_spec"), 8000),
            json_block("Future-State Design Brief", state.get("future_state_brief"), 8000),
        ],
    )
    response = invoke_llm(
        prompt,
        schema=CRITIQUE_SCHEMA,
        trace_context=state.get("trace_context"),
        model=config.model,
        reasoning_effort=config.reasoning_effort,
        temperature=config.temperature,
    )
    if not isinstance(response, dict):
        raise ValueError("Critique LLM response must be a JSON object.")
    return response


def _merge_comments(findings: list[str], llm_result: dict[str, Any] | None) -> str:
    comments: list[str] = []
    if findings:
        comments.append("Deterministic critique findings:")
        comments.extend(f"- {finding}" for finding in findings)
    if llm_result:
        llm_comments = str(llm_result.get("comments") or "").strip()
        if llm_comments:
            comments.append("LLM critique comments:")
            comments.append(llm_comments)
        evidence = llm_result.get("evidence")
        if isinstance(evidence, list) and evidence:
            comments.append("LLM critique evidence:")
            for item in evidence:
                if not isinstance(item, dict):
                    continue
                comments.append(
                    "- "
                    f"{item.get('source', 'source not provided')}: expected "
                    f"{item.get('expected_value', 'value not provided')}; observed "
                    f"{item.get('observed_issue', 'issue not provided')}"
                )
    return "\n".join(comments).strip()


def _affected_sections(llm_result: dict[str, Any] | None) -> list[ReviewSection]:
    sections = ["implementation_readiness", "phased_plan", "diagrams", "safety"]
    if llm_result and isinstance(llm_result.get("affected_sections"), list):
        sections.extend(str(section) for section in llm_result["affected_sections"])
    valid = [
        section
        for section in dict.fromkeys(sections)
        if section in ALLOWED_CRITIQUE_SECTIONS
    ]
    return valid  # type: ignore[return-value]


def _llm_rejection_has_concrete_evidence(llm_result: dict[str, Any] | None) -> bool:
    if not llm_result or llm_result.get("decision") != "rejected":
        return False
    evidence = llm_result.get("evidence")
    if not isinstance(evidence, list):
        return False
    for item in evidence:
        if not isinstance(item, dict):
            continue
        source = str(item.get("source") or "").strip()
        expected = str(item.get("expected_value") or "").strip()
        observed = str(item.get("observed_issue") or "").strip()
        source_lower = source.lower()
        if (
            "llm architecture additions" in source_lower
            or "additional architecture" in source_lower
            or "architecture additions" in source_lower
        ):
            continue
        if source and expected and observed:
            return True
    return False


def _llm_rejection_conflicts_with_future_state(
    state: Agent4State,
    llm_result: dict[str, Any] | None,
) -> bool:
    if not llm_result or llm_result.get("decision") != "rejected":
        return False
    target_platform = selected_target_platform(state.get("future_state_brief"), "")
    if not target_platform:
        return False
    rejection_text = " ".join(
        [
            str(llm_result.get("comments") or ""),
            str(llm_result.get("evidence") or ""),
        ]
    ).lower()
    return (
        target_platform.lower() in _normalize(state.get("migration_plan_md", ""))
        and "target" in rejection_text
        and any(term in rejection_text for term in ("not exposed", "unsupported", "invent"))
    )


def critique_review(state: Agent4State) -> Agent4State:
    """Run automated critique before exposing the draft to HITL."""
    run_id = state["run_id"]
    log_extra = {"run_id": run_id, "node": "critique_review"}
    with log_context(run_id=run_id, node="critique_review"):
        logger.info("Starting critique_review node.", extra=log_extra)
        if not state.get("migration_plan_md"):
            raise ValueError("critique_review requires migration_plan_md.")

        critique_iteration = int(state.get("critique_iteration", 0)) + 1
        critique_rejection_count = int(state.get("critique_rejection_count", 0))
        max_iterations = int(state.get("max_critique_iterations", 2))
        findings = _deterministic_findings(state)

        llm_result = None
        llm_used = False
        if state.get("enable_llm_generation") is not False:
            llm_result = _llm_critique(state, findings)
            llm_used = True

        llm_rejected = _llm_rejection_has_concrete_evidence(llm_result)
        if llm_rejected and _llm_rejection_conflicts_with_future_state(state, llm_result):
            llm_rejected = False
        decision = "rejected" if findings or llm_rejected else "approved"
        comments = _merge_comments(findings, llm_result)
        affected_sections = _affected_sections(llm_result) if decision == "rejected" else []
        next_rejection_count = (
            critique_rejection_count + 1 if decision == "rejected" else 0
        )

        if decision == "rejected" and next_rejection_count > max_iterations:
            logger.warning(
                "Maximum Agent 4 critique iterations reached before HITL; "
                "routing draft to human review with critique findings.",
                extra=log_extra,
            )
            comments = (
                "Automated Agent 4 critique reached the maximum configured "
                f"iterations ({max_iterations}). Human review is required before "
                "final architecture artifacts are generated.\n\n"
                + comments
            ).strip()
            decision = "approved"
            affected_sections = []
            next_rejection_count = 0

        section_feedback = dict(state.get("section_feedback", {}))
        for section in affected_sections:
            existing = section_feedback.get(section)
            section_feedback[section] = (
                f"{existing}\n\n{comments}".strip() if existing else comments
            )

        critique_history = list(state.get("critique_history", []))
        critique_history.append(
            {
                "iteration": critique_iteration,
                "cycle_rejection_count": next_rejection_count,
                "decision": decision,
                "comments": comments,
                "affected_sections": affected_sections,
                "llm_used": llm_used,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        )

        logger.info(
            "Completed critique_review node with decision=%s.",
            decision,
            extra=log_extra,
        )
        return {
            "critique_decision": decision,
            "critique_comments": comments or None,
            "critique_affected_sections": affected_sections or None,
            "critique_iteration": critique_iteration,
            "critique_rejection_count": next_rejection_count,
            "critique_history": critique_history,
            "sections_to_regenerate": affected_sections,
            "section_feedback": section_feedback,
            "llm_task_configs": record_llm_task_config(state, "critique_review"),
        }
