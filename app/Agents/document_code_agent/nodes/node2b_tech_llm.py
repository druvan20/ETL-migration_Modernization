# filename: nodes/node2b_tech_llm.py

"""Node 2b — Technical Spec LLM (3 parallel OpenAI calls)."""
from __future__ import annotations

import asyncio
import json
from typing import Any

from ..config import settings
from ..llm.openai_client import get_openai_client
from ..llm.prompts import (
    PROMPT_TECH_DQ_ISSUES,
    PROMPT_TECH_ERROR_PATTERNS,
    PROMPT_TECH_PSEUDOCODE,
    SYSTEM_TECHNICAL,
)
from ..observability.tracer import get_tracer
from ..schemas.migration_context import AgentPhaseStatus, MigrationContextState
from ..schemas.technical_spec import (
    DataQualityIssue,
    ErrorHandlingPatternOut,
    PseudocodeBlock,
)


def _dump(obj: Any) -> str:
    return json.dumps(obj, default=str, indent=2)


def _text(value: Any, fallback: str) -> str:
    if value is None:
        return fallback
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or fallback
    return str(value)


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return str(value)


def _normalise_error_pattern(raw_pattern: Any, index: int) -> ErrorHandlingPatternOut:
    if not isinstance(raw_pattern, dict):
        raw_pattern = {"behaviour": raw_pattern}

    pattern_id = raw_pattern.get("pattern_id") or raw_pattern.get("pattern")
    behaviour = (
        raw_pattern.get("behaviour")
        or raw_pattern.get("behavior")
        or raw_pattern.get("description")
        or raw_pattern.get("note")
    )

    return ErrorHandlingPatternOut(
        pattern_id=_text(pattern_id, f"EH-{index:03d}"),
        location=_text(raw_pattern.get("location"), "unknown"),
        behaviour=_text(
            behaviour,
            "Behaviour not specified by LLM output; review Agent 1 error metadata.",
        ),
        risk=_optional_text(raw_pattern.get("risk")),
    )


def _normalise_dq_issue(raw_issue: Any, index: int) -> DataQualityIssue:
    if not isinstance(raw_issue, dict):
        raw_issue = {"description": raw_issue}

    description = (
        raw_issue.get("description")
        or raw_issue.get("note")
        or raw_issue.get("pattern")
        or raw_issue.get("issue")
    )
    severity = raw_issue.get("severity") or raw_issue.get("confidence") or "Medium"

    return DataQualityIssue(
        issue_id=_text(raw_issue.get("issue_id"), f"DQ-AUTO-{index:03d}"),
        severity=_text(severity, "Medium"),
        location=_optional_text(raw_issue.get("location")),
        description=_text(
            description,
            "Data quality metadata was supplied by Agent 1; review source details.",
        ),
        recommendation=_optional_text(raw_issue.get("recommendation"))
        or "Review and preserve the intended data quality behaviour during migration.",
    )


async def _call_pseudocode(ap_dict: dict[str, Any]) -> list[PseudocodeBlock]:
    client = get_openai_client()
    prompt = PROMPT_TECH_PSEUDOCODE.format(
        transformation_metadata_json=_dump(ap_dict["transformation_metadata"])
    )
    raw = await asyncio.to_thread(
        client.call_json,
        "generate_transformation_pseudocode",
        SYSTEM_TECHNICAL,
        prompt,
        settings.openai_model_heavy,
        0.1,
    )
    return [PseudocodeBlock(**b) for b in raw.get("pseudocode", [])]


async def _call_dq_issues(ap_dict: dict[str, Any]) -> list[DataQualityIssue]:
    client = get_openai_client()
    prompt = PROMPT_TECH_DQ_ISSUES.format(
        dq_metadata_json=_dump(ap_dict["dq_metadata"]),
        anti_patterns_json=_dump(
            ap_dict.get("semantic_findings", {}).get("anti_patterns_summary", {})
        ),
    )
    raw = await asyncio.to_thread(
        client.call_json,
        "identify_dq_issues",
        SYSTEM_TECHNICAL,
        prompt,
        settings.openai_model_light,
        0.1,
    )
    issues = [DataQualityIssue(**i) for i in raw.get("dq_issues", [])]
    if issues:
        return issues
    return [
        _normalise_dq_issue(issue, idx)
        for idx, issue in enumerate(ap_dict.get("dq_metadata", []), start=1)
    ]


async def _call_error_patterns(ap_dict: dict[str, Any]) -> list[ErrorHandlingPatternOut]:
    client = get_openai_client()
    prompt = PROMPT_TECH_ERROR_PATTERNS.format(
        error_handling_metadata_json=_dump(ap_dict["error_handling_metadata"])
    )
    raw = await asyncio.to_thread(
        client.call_json,
        "extract_error_handling_patterns",
        SYSTEM_TECHNICAL,
        prompt,
        settings.openai_model_light,
        0.1,
    )
    patterns = [
        _normalise_error_pattern(pattern, idx)
        for idx, pattern in enumerate(raw.get("error_patterns", []), start=1)
    ]
    if patterns:
        return patterns
    return [
        _normalise_error_pattern(pattern, idx)
        for idx, pattern in enumerate(
            ap_dict.get("error_handling_metadata", []),
            start=1,
        )
    ]


async def _run_parallel(state: MigrationContextState, targets: set[str]) -> dict[str, Any]:
    ap_dict = state.analysis_package.model_dump()
    coros = []
    keys = []
    if "pseudocode" in targets:
        coros.append(_call_pseudocode(ap_dict))
        keys.append("pseudocode")
    if "dq_issues" in targets:
        coros.append(_call_dq_issues(ap_dict))
        keys.append("dq_issues")
    if "error_patterns" in targets:
        coros.append(_call_error_patterns(ap_dict))
        keys.append("error_patterns")
    results = await asyncio.gather(*coros)
    return dict(zip(keys, results))


def node2b_tech_llm(state: MigrationContextState) -> MigrationContextState:
    tracer = get_tracer(run_id=state.run_id, pipeline_id=state.pipeline_id)
    state.agent_phase_status = AgentPhaseStatus.BUILDING_TECH_SPEC

    patch_fields = {
        t.split(":", 1)[1] for t in state.patch_targets if t.startswith("node2b:")
    }
    targets = patch_fields or {"pseudocode", "dq_issues", "error_patterns"}

    with tracer.span("node2b.tech_llm", targets=list(targets)):
        results = asyncio.run(_run_parallel(state, targets))

    tsd = state.technical_spec_draft
    if "pseudocode" in results:
        tsd.pseudocode = results["pseudocode"]
    if "dq_issues" in results:
        tsd.dq_issues = results["dq_issues"]
    if "error_patterns" in results:
        tsd.error_patterns = results["error_patterns"]
    state.technical_spec_draft = tsd

    state.patch_targets = [t for t in state.patch_targets if not t.startswith("node2b:")]
    state.token_usage_total = get_openai_client().token_meter.totals

    state.checkpoint(settings.checkpoint_dir, "node2b_done")
    return state
