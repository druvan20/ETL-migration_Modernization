from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.mmis_global_state import (
    AgentName,
    MacroReviewPhase,
    MMISGlobalState,
    OpenQuestionRecord,
    OpenQuestionStatus,
)

_AGENT_3_QUESTION_NOTE_PREFIX = "Grouped Agent 3 future-state questions: "
_AGENT_3_TOPIC_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "identity_business_keys",
        "identity and business key equivalence",
        ("customerid", "customer id", "business customer", "identifier", "identity", "same business"),
    ),
    (
        "join_unmatched_record_handling",
        "join and unmatched-record handling",
        ("unmatched", "join input", "join", "retain elsewhere"),
    ),
    (
        "privacy_sensitive_data",
        "privacy and sensitive-data handling",
        ("pii", "privacy", "personal", "sensitive", "regulated", "gender", "demographic"),
    ),
    (
        "invalid_null_domain_policy",
        "invalid, null, and domain-value policy",
        ("null", "blank", "unknown", "invalid", "out-of-domain", "allowed", "longer than"),
    ),
    (
        "numeric_precision_balances",
        "numeric precision and balance semantics",
        ("balance", "sum_balance", "precision", "zero-decimal", "decimal", "overflow", "currency"),
    ),
    (
        "status_membership_semantics",
        "status, churn, and membership semantics",
        ("exited", "churn", "isactivemember", "active member", "business meanings", "retained"),
    ),
    (
        "dataset_ownership_context",
        "dataset ownership and business context",
        ("authoritative business name", "owner", "dataset", "domain owner"),
    ),
    (
        "data_quality_filters_routing",
        "data-quality filters and routing rules",
        ("filter", "routing", "data-quality", "quality rules", "reject", "logged"),
    ),
    (
        "lineage_pattern_normalization",
        "lineage and repeated-pattern normalization",
        ("lineage", "duplicated mappings", "repeated transformation", "normalization"),
    ),
    (
        "target_security_controls",
        "target-state security controls",
        ("security control", "target-state security", "access", "classification"),
    ),
    (
        "target_platform_decision",
        "target platform decision",
        ("target platform", "gcp", "bigquery", "dataproc", "cloud"),
    ),
    (
        "volume_sla_sizing",
        "volume, SLA, and sizing assumptions",
        ("volume", "sla", "throughput", "sizing", "freshness", "runtime metrics"),
    ),
    (
        "retention_backfill_cutover",
        "retention, backfill, and cutover assumptions",
        ("retention", "backfill", "cutover", "tolerance window"),
    ),
    (
        "residency_compliance_review",
        "residency and compliance review",
        ("residency", "compliance", "reviewer role", "governance"),
    ),
    (
        "field_contracts",
        "field contracts and length constraints",
        ("contact field", "field length", "length", "six-character", "field contract"),
    ),
)
_AGENT_4_QUESTION_NOTE_PREFIX = "Grouped Agent 4 source questions: "
_EARLY_QUESTION_NOTE_PREFIX = "Grouped Agent 1/2 source questions: "
_EARLY_QUESTION_TOPIC_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "mainframe_runtime_configuration",
        "mainframe runtime configuration",
        ("cics", "ims", "jes", "sit", "region", "trace", "listener", "mto", "batch", "jcl"),
    ),
    (
        "deployment_service_controls",
        "deployment and service controls",
        ("deploy", "deployment", "service", "listener", "endpoint", "cgi", "upload", "wsdl", "j2ee"),
    ),
    (
        "identity_key_field_formats",
        "identity keys and field formats",
        ("customer", "account", "contact", "key", "id", "identifier", "pic", "maxlength", "field"),
    ),
    (
        "data_access_indexes",
        "data access keys and indexes",
        ("index", "rid", "startbr", "read", "browse", "cursor", "alternate key"),
    ),
    (
        "business_rule_semantics",
        "business rule semantics",
        ("rule", "calculation", "custom transformation", "semantics", "status", "case", "balance", "amount", "transaction", "date"),
    ),
    (
        "error_exception_handling",
        "error and exception handling",
        ("error", "exception", "not found", "duplicate", "invalid", "abend", "reject"),
    ),
    (
        "security_access_controls",
        "security and access controls",
        ("security", "access", "password", "credential", "auth", "permission", "role"),
    ),
    (
        "documentation_lineage_gaps",
        "documentation and lineage gaps",
        ("missing", "unknown", "undocumented", "lineage", "dependency", "copybook", "include"),
    ),
)
_AGENT_4_TOPIC_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "identity_business_keys",
        "identity and business key equivalence",
        ("customerid", "customer id", "business customer", "business key", "identity", "equivalence", "identifier", "primary key", "same business"),
    ),
    (
        "join_unmatched_record_handling",
        "join and unmatched-record handling",
        ("unmatched", "join input", "join", "retain elsewhere"),
    ),
    (
        "privacy_demographic_fields",
        "privacy and demographic-field handling",
        ("gender", "privacy", "non-binary", "reporting", "aggregation"),
    ),
    (
        "numeric_precision_and_balances",
        "numeric precision and balance handling",
        ("balance", "numeric precision", "decimal", "overflow", "amount"),
    ),
    (
        "invalid_null_value_policy",
        "invalid, null, and unknown value policy",
        ("null", "blank", "unknown", "invalid", "nonnumeric", "longer than"),
    ),
    (
        "age_eligibility_policy",
        "age eligibility and minor-record policy",
        ("age", "< 18", "minor"),
    ),
    (
        "status_membership_semantics",
        "status and membership semantics",
        ("isactivemember", "active member", "allowed values", "business meanings", "status"),
    ),
    (
        "partitioning_strategy",
        "partitioning strategy",
        ("partition", "clustering", "watermark"),
    ),
    (
        "service_binding_target_platform",
        "target service binding and platform choice",
        ("service binding", "target service", "target platform", "dataproc", "bigquery", "composer"),
    ),
    (
        "sizing_capacity_performance",
        "sizing, capacity, and performance assumptions",
        ("sizing", "capacity", "performance", "throughput", "sla", "volume", "scale"),
    ),
    (
        "retention_purge_policy",
        "retention and purge policy",
        ("retention", "purge", "archive", "ttl"),
    ),
    (
        "security_compliance_data_protection",
        "security, compliance, and data protection controls",
        ("pii", "security", "compliance", "encryption", "iam", "access", "privacy"),
    ),
    (
        "orchestration_scheduling",
        "orchestration and scheduling approach",
        ("schedule", "scheduler", "orchestration", "composer", "dag", "dependency"),
    ),
    (
        "validation_reconciliation",
        "validation and reconciliation approach",
        ("validation", "reconciliation", "quality", "acceptance", "test"),
    ),
    (
        "rollback_recovery_cutover",
        "rollback, recovery, and cutover approach",
        ("rollback", "recovery", "cutover", "rerun", "checkpoint", "parallel run"),
    ),
    (
        "cost_finops",
        "cost and FinOps assumptions",
        ("cost", "finops", "budget", "reservation"),
    ),
    (
        "schema_contracts",
        "schema and data contract decisions",
        ("schema", "contract", "datatype", "field", "table", "mapping", "output grain", "output naming", "aggregate results"),
    ),
)


def refresh_open_questions_for_node(
    state: MMISGlobalState,
    node_name: str,
) -> MMISGlobalState:
    """Refresh orchestrator-owned open questions after an agent completes."""

    if node_name == "agent_1":
        extracted = _extract_agent_1_open_questions(state)
    elif node_name == "agent_2":
        extracted = [
            *_extract_agent_1_open_questions(state),
            *_extract_agent_2_open_questions(state),
        ]
    elif node_name == "agent_3":
        if not state.future_state_brief_ref:
            return state
        extracted = _extract_agent_3_open_questions(
            state.future_state_brief_ref,
        )
    elif node_name == "agent_4":
        extracted = _extract_agent_4_open_questions(state)
    elif node_name == "agent_5":
        state.open_questions = _drop_agent_5_implementation_questions(state.open_questions)
        return state
    else:
        return state
    if not extracted:
        return state

    state.open_questions = _merge_open_questions(
        state.open_questions,
        extracted,
    )
    return state


def _drop_agent_5_implementation_questions(
    questions: list[OpenQuestionRecord],
) -> list[OpenQuestionRecord]:
    return [
        question
        for question in questions
        if not (
            question.source_agent == AgentName.AGENT_5
            and question.review_phase == MacroReviewPhase.IMPLEMENTATION
        )
    ]


def answer_open_question(
    state: MMISGlobalState,
    *,
    question_id: str,
    reviewer: str,
    answer: str,
    status: str | OpenQuestionStatus = OpenQuestionStatus.ANSWERED,
    notes: str | None = None,
) -> OpenQuestionRecord:
    """Store a human answer against a known open question."""

    question_status = OpenQuestionStatus(status)
    for idx, question in enumerate(state.open_questions):
        if question.question_id != question_id:
            continue
        updated = question.model_copy(
            update={
                "status": question_status,
                "answer": answer,
                "answered_by": reviewer,
                "answered_at": _utc_now(),
                "notes": notes,
                "updated_at": _utc_now(),
            }
        )
        state.open_questions[idx] = updated
        return updated
    raise KeyError(question_id)


def _extract_agent_3_open_questions(
    artifact_ref: str,
) -> list[OpenQuestionRecord]:
    path = Path(artifact_ref)
    if not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError:
        return []

    reviewer_roles = _string_list(payload.get("hitl_gate", {}).get("reviewer_roles"))
    records: list[OpenQuestionRecord] = []
    for question in _string_list(payload.get("open_questions_for_sme")):
        records.append(
            _record(
                question=question,
                artifact_ref=artifact_ref,
                section="open_questions_for_sme",
                reviewer_roles=reviewer_roles,
                evidence_refs=[],
                blocking=True,
            )
        )

    for rule in payload.get("business_rules", {}).get("rules", []):
        rule_questions = _string_list(rule.get("open_questions"))
        for question in rule_questions:
            records.append(
                _record(
                    question=question,
                    artifact_ref=artifact_ref,
                    section=f"business_rules.{rule.get('rule_id', 'unknown')}",
                    reviewer_roles=reviewer_roles,
                    evidence_refs=_string_list(rule.get("evidence_refs")),
                    blocking=bool(rule.get("blocking_decision_required")),
                )
            )

    records.extend(
        _records_from_blocking_items(
            payload.get("workload_profile", {}).get("scalability_constraints", []),
            artifact_ref=artifact_ref,
            reviewer_roles=reviewer_roles,
            section_prefix="workload_profile.scalability_constraints",
            question_builder=_recommendation_question,
        )
    )
    records.extend(
        _records_from_blocking_items(
            payload.get("sizing_cost_assumptions", {}).get("assumptions", []),
            artifact_ref=artifact_ref,
            reviewer_roles=reviewer_roles,
            section_prefix="sizing_cost_assumptions.assumptions",
            question_builder=_sizing_question,
        )
    )
    records.extend(
        _records_from_blocking_items(
            payload.get("governance_review", {}).get("findings", []),
            artifact_ref=artifact_ref,
            reviewer_roles=reviewer_roles,
            section_prefix="governance_review.findings",
            question_builder=_governance_question,
        )
    )
    records.extend(
        _records_from_blocking_items(
            payload.get("risk_redesign_register", {}).get("risks", []),
            artifact_ref=artifact_ref,
            reviewer_roles=reviewer_roles,
            section_prefix="risk_redesign_register.risks",
            question_builder=_risk_question,
        )
    )
    records.extend(
        _records_from_input_contract_issues(
            payload.get("input_contract", {}).get("issues", []),
            artifact_ref=artifact_ref,
            reviewer_roles=reviewer_roles,
        )
    )

    return _select_review_questions(records)


def _extract_agent_1_open_questions(
    state: MMISGlobalState,
) -> list[OpenQuestionRecord]:
    if not state.analysis_report_ref:
        return []
    items = _open_question_items_from_json(state.analysis_report_ref)
    artifact_ref = _agent_1_open_questions_artifact_ref(state) or state.analysis_report_ref
    return _records_from_early_question_items(
        items,
        artifact_ref=artifact_ref,
        section_prefix="agent_1.open_questions",
        source_agent=AgentName.AGENT_1,
    )


def _extract_agent_2_open_questions(
    state: MMISGlobalState,
) -> list[OpenQuestionRecord]:
    if not state.metadata_sidecar_ref:
        return []
    items = _open_question_items_from_json(state.metadata_sidecar_ref)
    return _records_from_early_question_items(
        items,
        artifact_ref=state.metadata_sidecar_ref,
        section_prefix="agent_2.open_questions",
        source_agent=AgentName.AGENT_2,
    )


def _open_question_items_from_json(
    artifact_ref: str,
) -> list[dict[str, Any]]:
    path = Path(artifact_ref)
    if not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError:
        return []

    raw = payload.get("open_questions")
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict)]
    if isinstance(raw, dict):
        items: list[dict[str, Any]] = []
        for value in raw.values():
            if isinstance(value, list):
                items.extend(item for item in value if isinstance(item, dict))
        return items
    return []


def _agent_1_open_questions_artifact_ref(state: MMISGlobalState) -> str | None:
    if not state.workspace_path:
        return None
    path = Path(state.workspace_path) / "output" / "docs" / "readme" / "open_questions.md"
    return str(path) if path.is_file() else None


def _records_from_early_question_items(
    items: list[dict[str, Any]],
    *,
    artifact_ref: str,
    section_prefix: str,
    source_agent: AgentName,
) -> list[OpenQuestionRecord]:
    records: list[OpenQuestionRecord] = []
    for idx, item in enumerate(items):
        question = str(
            item.get("description")
            or item.get("question")
            or item.get("suggested_clarification")
            or ""
        ).strip()
        if not question:
            continue
        severity = str(item.get("severity") or "").strip().lower()
        category = str(item.get("category") or "source ambiguity").strip()
        clarification = str(item.get("suggested_clarification") or "").strip()
        evidence_refs = _early_question_evidence_refs(item)
        if clarification and clarification.lower() not in question.lower():
            question = f"{question} Clarification needed: {clarification}."
        records.append(
            _record(
                question=question,
                artifact_ref=artifact_ref,
                section=f"{section_prefix}.{idx}",
                reviewer_roles=["SME", "Data Platform Lead"],
                evidence_refs=evidence_refs,
                blocking=severity in {"high", "critical"} or category != "source ambiguity",
                source_agent=source_agent,
                review_phase=None,
            )
        )
    return _select_review_questions(records)


def _early_question_evidence_refs(item: dict[str, Any]) -> list[str]:
    ref = item.get("affected_code_reference")
    if isinstance(ref, dict):
        file_id = str(ref.get("file_id") or "").strip()
        line = ref.get("line")
        snippet = str(ref.get("snippet") or "").strip()
        parts = []
        if file_id:
            parts.append(file_id)
        if line is not None:
            parts.append(f"line {line}")
        if snippet:
            parts.append(snippet[:120])
        return [": ".join(parts)] if parts else []
    return _string_list(item.get("evidence_refs"))
def _extract_agent_4_open_questions(
    state: MMISGlobalState,
) -> list[OpenQuestionRecord]:
    records: list[OpenQuestionRecord] = []
    records.extend(_extract_agent_4_build_spec_questions(state.build_spec_ref))
    records.extend(_extract_agent_4_manifest_questions(state))
    return _select_review_questions(records)


def _extract_agent_4_build_spec_questions(
    artifact_ref: str | None,
) -> list[OpenQuestionRecord]:
    if not artifact_ref:
        return []
    path = Path(artifact_ref)
    if not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError:
        return []

    records: list[OpenQuestionRecord] = []
    for idx, unit in enumerate(payload.get("implementation_units", [])):
        if not isinstance(unit, dict):
            continue
        unit_id = str(unit.get("unit_id") or unit.get("pipeline_id") or idx)
        for question_idx, question in enumerate(_string_list(unit.get("hitl_prerequisites"))):
            records.append(
                _record(
                    question=question,
                    artifact_ref=artifact_ref,
                    section=f"implementation_units.{unit_id}.hitl_prerequisites.{question_idx}",
                    reviewer_roles=["Cloud Architect", "Data Platform Lead"],
                    evidence_refs=_string_list(unit.get("source_jobs")),
                    blocking=True,
                    source_agent=AgentName.AGENT_4,
                    review_phase=MacroReviewPhase.ARCHITECTURE,
                )
            )
    return records


def _extract_agent_4_manifest_questions(
    state: MMISGlobalState,
) -> list[OpenQuestionRecord]:
    records: list[OpenQuestionRecord] = []
    for field_name in (
        "build_spec_ref",
        "migration_plan_ref",
        "architecture_diagram_ref",
        "diagram_ref",
        "adrs_ref",
    ):
        artifact_ref = getattr(state, field_name, None)
        if artifact_ref and Path(artifact_ref).is_file():
            continue
        records.append(
            _record(
                question=f"Agent 4 architecture review is missing required artifact ref {field_name}.",
                artifact_ref=artifact_ref or "",
                section=f"agent_4.required_refs.{field_name}",
                reviewer_roles=["Cloud Architect"],
                evidence_refs=[],
                blocking=True,
                source_agent=AgentName.AGENT_4,
                review_phase=MacroReviewPhase.ARCHITECTURE,
            )
        )
    return records


def _extract_agent_5_open_questions(
    artifact_ref: str,
) -> list[OpenQuestionRecord]:
    path = Path(artifact_ref)
    if not path.is_file():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError:
        return []

    records: list[OpenQuestionRecord] = []
    for idx, result in enumerate(payload.get("validation_results", [])):
        if not isinstance(result, dict):
            continue
        status = str(result.get("status") or "").upper()
        severity = str(result.get("severity") or "").upper()
        message = str(result.get("message") or "").strip()
        if status == "PASS":
            continue
        if status not in {"FAIL", "WARNING", "WARN"} and severity not in {"BLOCKING", "WARNING"}:
            continue
        check_name = str(result.get("check_name") or f"validation_{idx}")
        pipeline_id = result.get("pipeline_id")
        question = _agent_5_validation_question(check_name, message, pipeline_id)
        records.append(
            _record(
                question=question,
                artifact_ref=artifact_ref,
                section=f"agent_5.validation.{check_name}",
                reviewer_roles=["Data Engineer", "Platform Engineer"],
                evidence_refs=[str(result.get("path"))] if result.get("path") else [],
                blocking=(status == "FAIL" or severity == "BLOCKING"),
                source_agent=AgentName.AGENT_5,
                review_phase=MacroReviewPhase.IMPLEMENTATION,
            )
        )
    return _select_review_questions(records)


def _agent_5_validation_question(
    check_name: str,
    message: str,
    pipeline_id: Any,
) -> str:
    scope = f" for pipeline {pipeline_id}" if pipeline_id else ""
    detail = message or "Agent 5 validation needs reviewer confirmation."
    return f"How should the generated implementation handle {check_name}{scope}? {detail}"
def _records_from_blocking_items(
    items: Any,
    *,
    artifact_ref: str,
    reviewer_roles: list[str],
    section_prefix: str,
    question_builder: Any,
) -> list[OpenQuestionRecord]:
    if not isinstance(items, list):
        return []

    records: list[OpenQuestionRecord] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        if not bool(item.get("blocking_decision_required")):
            continue
        question = question_builder(item)
        if not question:
            continue
        item_id = _item_identifier(item, idx)
        records.append(
            _record(
                question=question,
                artifact_ref=artifact_ref,
                section=f"{section_prefix}.{item_id}",
                reviewer_roles=reviewer_roles,
                evidence_refs=_string_list(item.get("evidence_refs")),
                blocking=True,
            )
        )
    return records


def _records_from_input_contract_issues(
    issues: Any,
    *,
    artifact_ref: str,
    reviewer_roles: list[str],
) -> list[OpenQuestionRecord]:
    if not isinstance(issues, list):
        return []

    records: list[OpenQuestionRecord] = []
    for idx, issue in enumerate(issues):
        if not isinstance(issue, dict) or not bool(issue.get("blocking")):
            continue
        field = str(issue.get("field") or "input contract")
        message = str(issue.get("message") or "Blocking input contract issue.")
        records.append(
            _record(
                question=f"Please resolve the blocking input issue for {field}: {message}",
                artifact_ref=artifact_ref,
                section=f"input_contract.issues.{idx}",
                reviewer_roles=reviewer_roles,
                evidence_refs=[],
                blocking=True,
            )
        )
    return records


def _recommendation_question(item: dict[str, Any]) -> str:
    title = str(item.get("title") or "Architecture validation needed")
    recommendation = str(item.get("recommendation") or item.get("rationale") or "")
    if recommendation:
        return f"Please confirm the decision for {title}: {recommendation}"
    return f"Please confirm the decision for {title}."


def _sizing_question(item: dict[str, Any]) -> str:
    title = str(item.get("title") or "Sizing assumption")
    value = str(item.get("value") or "unknown")
    rationale = str(item.get("rationale") or "Architecture and cost planning depend on this value.")
    if value.lower() == "unknown":
        return f"What value should Architecture use for {title}? {rationale}"
    return f"Please confirm {title} = {value}. {rationale}"


def _governance_question(item: dict[str, Any]) -> str:
    title = str(item.get("title") or "Governance finding")
    recommendation = str(item.get("recommendation") or "Provide the required governance decision.")
    return f"What governance decision is required for {title}? {recommendation}"


def _risk_question(item: dict[str, Any]) -> str:
    title = str(item.get("title") or "Migration risk")
    mitigation = str(
        item.get("mitigation")
        or item.get("redesign_recommendation")
        or "Provide the required mitigation decision."
    )
    return f"What mitigation or redesign decision is required for {title}? {mitigation}"


def _item_identifier(item: dict[str, Any], idx: int) -> str:
    for field_name in (
        "assumption_id",
        "finding_id",
        "risk_id",
        "criterion_id",
        "rule_id",
        "step_id",
        "title",
    ):
        value = item.get(field_name)
        if value:
            return str(value)
    return str(idx)


def _record(
    *,
    question: str,
    artifact_ref: str,
    section: str,
    reviewer_roles: list[str],
    evidence_refs: list[str],
    blocking: bool,
    source_agent: AgentName = AgentName.AGENT_3,
    review_phase: MacroReviewPhase | None = MacroReviewPhase.FUTURE_STATE,
) -> OpenQuestionRecord:
    now = _utc_now()
    return OpenQuestionRecord(
        question_id=_question_id(source_agent.value, section, question),
        question=question,
        source_agent=source_agent,
        artifact_ref=artifact_ref,
        section=section,
        review_phase=review_phase,
        reviewer_roles=reviewer_roles,
        evidence_refs=evidence_refs,
        blocking=blocking,
        created_at=now,
        updated_at=now,
    )


def _merge_open_questions(
    existing: list[OpenQuestionRecord],
    extracted: list[OpenQuestionRecord],
) -> list[OpenQuestionRecord]:
    extracted_by_id = {question.question_id: question for question in extracted}
    extracted_by_key = {_review_question_key(question): question for question in extracted}
    merged: list[OpenQuestionRecord] = []
    seen: set[str] = set()
    seen_keys: set[str] = set()

    for question in existing:
        question_key = _review_question_key(question)
        replacement = extracted_by_id.get(question.question_id) or extracted_by_key.get(
            question_key,
        )
        if replacement is None:
            merged.append(question)
            seen.add(question.question_id)
            seen_keys.add(question_key)
            continue
        merged.append(
            replacement.model_copy(
                update={
                    "status": question.status,
                    "answer": question.answer,
                    "answered_by": question.answered_by,
                    "answered_at": question.answered_at,
                    "notes": question.notes,
                    "created_at": question.created_at or replacement.created_at,
                }
            )
        )
        seen.add(question.question_id)
        seen.add(replacement.question_id)
        seen_keys.add(question_key)
        seen_keys.add(_review_question_key(replacement))

    for question in extracted:
        question_key = _review_question_key(question)
        if question.question_id not in seen and question_key not in seen_keys:
            merged.append(question)
            seen_keys.add(question_key)

    return _dedupe_by_review_key(merged)


def _dedupe_by_review_key(
    records: list[OpenQuestionRecord],
) -> list[OpenQuestionRecord]:
    by_key: dict[str, OpenQuestionRecord] = {}
    for record in records:
        key = _review_question_key(record)
        existing = by_key.get(key)
        if existing is None:
            by_key[key] = record
            continue
        by_key[key] = _merge_duplicate_review_record(existing, record)
    return list(by_key.values())


def _merge_duplicate_review_record(
    first: OpenQuestionRecord,
    second: OpenQuestionRecord,
) -> OpenQuestionRecord:
    merged = _merge_question_topic(first, second)
    answered = _answered_record(first, second)
    if answered is None:
        return merged
    return merged.model_copy(
        update={
            "status": answered.status,
            "answer": answered.answer,
            "answered_by": answered.answered_by,
            "answered_at": answered.answered_at,
            "notes": answered.notes or merged.notes,
        }
    )


def _answered_record(
    first: OpenQuestionRecord,
    second: OpenQuestionRecord,
) -> OpenQuestionRecord | None:
    if first.status != OpenQuestionStatus.OPEN:
        return first
    if second.status != OpenQuestionStatus.OPEN:
        return second
    return None
def _dedupe_records(records: list[OpenQuestionRecord]) -> list[OpenQuestionRecord]:
    by_id: dict[str, OpenQuestionRecord] = {}
    for record in records:
        by_id.setdefault(record.question_id, record)
    return list(by_id.values())


def _select_review_questions(
    records: list[OpenQuestionRecord],
) -> list[OpenQuestionRecord]:
    deduped_by_topic: dict[str, OpenQuestionRecord] = {}
    for record in records:
        key = _review_question_key(record)
        existing = deduped_by_topic.get(key)
        if existing is None:
            deduped_by_topic[key] = record
            continue
        deduped_by_topic[key] = _merge_question_topic(existing, record)

    selected = sorted(
        deduped_by_topic.values(),
        key=_question_priority,
        reverse=True,
    )
    return [_normalise_review_question(record) for record in selected]


def _normalise_review_question(record: OpenQuestionRecord) -> OpenQuestionRecord:
    if _is_agent_3_future_state_question(record):
        topic_key = _agent_3_record_topic_key(record)
        section = f"agent_3.future_state_questions.{topic_key}"
        if record.section == section:
            return record
        return record.model_copy(
            update={
                "question_id": _question_id(
                    record.source_agent.value,
                    f"future_state.{topic_key}",
                    record.question,
                ),
                "section": section,
            }
        )
    if _is_agent_4_architecture_question(record):
        topic_key = _agent_4_record_topic_key(record)
        section = f"agent_4.architecture_questions.{topic_key}"
        if record.section == section:
            return record
        return record.model_copy(
            update={
                "question_id": _question_id(
                    record.source_agent.value,
                    f"architecture.{topic_key}",
                    record.question,
                ),
                "section": section,
            }
        )
    if _is_agent_5_implementation_question(record):
        topic_key = _agent_5_record_topic_key(record)
        section = f"agent_5.implementation_questions.{topic_key}"
        if record.section == section:
            return record
        return record.model_copy(
            update={
                "question_id": _question_id(
                    record.source_agent.value,
                    f"implementation.{topic_key}",
                    record.question,
                ),
                "section": section,
            }
        )
    return record


def _merge_question_topic(
    first: OpenQuestionRecord,
    second: OpenQuestionRecord,
) -> OpenQuestionRecord:
    primary, secondary = (
        (first, second)
        if _question_priority(first) >= _question_priority(second)
        else (second, first)
    )
    sections = [item for item in (first.section, second.section) if item]
    merged_section = primary.section
    if len(set(sections)) > 1:
        merged_section = "multiple"

    merged_refs = _merge_string_lists(
        first.evidence_refs,
        second.evidence_refs,
    )
    update = {
        "reviewer_roles": _merge_string_lists(
            first.reviewer_roles,
            second.reviewer_roles,
        ),
        "evidence_refs": merged_refs,
        "blocking": first.blocking or second.blocking,
        "section": merged_section,
        "created_at": first.created_at or second.created_at,
        "updated_at": _utc_now(),
    }

    if _is_early_human_gateway_question(primary) and _is_early_human_gateway_question(secondary):
        topic_key = _early_record_topic_key(primary)
        raw_questions = _merge_string_lists(
            _raw_group_questions(first),
            _raw_group_questions(second),
        )
        umbrella_question = _early_umbrella_question(topic_key, merged_refs)
        update.update(
            {
                "question_id": _question_id(
                    "human_gateway",
                    f"open_questions.{topic_key}",
                    umbrella_question,
                ),
                "question": umbrella_question,
                "section": f"human_gateway.open_questions.{topic_key}",
                "notes": _early_group_notes(raw_questions),
            }
        )

    if _is_agent_3_future_state_question(primary) and _is_agent_3_future_state_question(secondary):
        topic_key = _agent_3_record_topic_key(primary)
        raw_questions = _merge_string_lists(
            _raw_group_questions(first),
            _raw_group_questions(second),
        )
        umbrella_question = _agent_3_umbrella_question(topic_key, merged_refs)
        update.update(
            {
                "question_id": _question_id(
                    primary.source_agent.value,
                    f"future_state.{topic_key}",
                    umbrella_question,
                ),
                "question": umbrella_question,
                "section": f"agent_3.future_state_questions.{topic_key}",
                "notes": _agent_3_group_notes(raw_questions),
            }
        )
    if _is_agent_4_architecture_question(primary) and _is_agent_4_architecture_question(secondary):
        topic_key = _agent_4_record_topic_key(primary)
        raw_questions = _merge_string_lists(
            _raw_group_questions(first),
            _raw_group_questions(second),
        )
        umbrella_question = _agent_4_umbrella_question(topic_key, merged_refs)
        update.update(
            {
                "question_id": _question_id(
                    primary.source_agent.value,
                    f"architecture.{topic_key}",
                    umbrella_question,
                ),
                "question": umbrella_question,
                "section": f"agent_4.architecture_questions.{topic_key}",
                "notes": _agent_4_group_notes(raw_questions),
            }
        )

    if _is_agent_5_implementation_question(primary) and _is_agent_5_implementation_question(secondary):
        topic_key = _agent_5_record_topic_key(primary)
        raw_questions = _merge_string_lists(
            _raw_group_questions(first),
            _raw_group_questions(second),
        )
        umbrella_question = _agent_5_umbrella_question(topic_key, merged_refs)
        update.update(
            {
                "question_id": _question_id(
                    primary.source_agent.value,
                    f"implementation.{topic_key}",
                    umbrella_question,
                ),
                "question": umbrella_question,
                "section": f"agent_5.implementation_questions.{topic_key}",
                "notes": _agent_5_group_notes(raw_questions),
            }
        )

    return primary.model_copy(update=update)

def _review_question_key(record: OpenQuestionRecord) -> str:
    if _is_early_human_gateway_question(record):
        return ":".join(
            (
                "human_gateway",
                _early_record_topic_key(record),
            )
        )
    if _is_agent_3_future_state_question(record):
        return ":".join(
            (
                record.source_agent.value,
                str(record.review_phase.value if record.review_phase else ""),
                _agent_3_record_topic_key(record),
            )
        )
    if _is_agent_4_architecture_question(record):
        return ":".join(
            (
                record.source_agent.value,
                str(record.review_phase.value if record.review_phase else ""),
                _agent_4_record_topic_key(record),
            )
        )
    if _is_agent_5_implementation_question(record):
        return ":".join(
            (
                record.source_agent.value,
                str(record.review_phase.value if record.review_phase else ""),
                _agent_5_record_topic_key(record),
            )
        )
    return _ambiguity_key(record)


def _is_agent_3_future_state_question(record: OpenQuestionRecord) -> bool:
    return record.source_agent == AgentName.AGENT_3 and record.review_phase == MacroReviewPhase.FUTURE_STATE


def _agent_3_record_topic_key(record: OpenQuestionRecord) -> str:
    prefix = "agent_3.future_state_questions."
    if record.section and record.section.startswith(prefix):
        return record.section.removeprefix(prefix)
    return _agent_3_question_topic_key(record.question)


def _agent_3_question_topic_key(question: str) -> str:
    text = _normalised_question(question)
    for topic_key, _label, patterns in _AGENT_3_TOPIC_RULES:
        if any(pattern in text for pattern in patterns):
            return topic_key
    return "future_state_decision_" + _slug(_ambiguity_text(question))


def _agent_3_topic_label(topic_key: str) -> str:
    for candidate_key, label, _patterns in _AGENT_3_TOPIC_RULES:
        if candidate_key == topic_key:
            return label
    return "future-state decision"


def _agent_3_umbrella_question(topic_key: str, evidence_refs: list[str]) -> str:
    label = _agent_3_topic_label(topic_key)
    scope = _source_scope(evidence_refs)
    if scope:
        return f"Confirm the {label} for {scope}."
    return f"Confirm the {label} for the future-state design."
def _is_agent_4_architecture_question(record: OpenQuestionRecord) -> bool:
    return (
        record.source_agent == AgentName.AGENT_4
        and record.review_phase == MacroReviewPhase.ARCHITECTURE
    )



def _is_agent_5_implementation_question(record: OpenQuestionRecord) -> bool:
    return (
        record.source_agent == AgentName.AGENT_5
        and record.review_phase == MacroReviewPhase.IMPLEMENTATION
    )


def _agent_5_record_topic_key(record: OpenQuestionRecord) -> str:
    prefix = "agent_5.implementation_questions."
    if record.section and record.section.startswith(prefix):
        return record.section.removeprefix(prefix)
    if record.section and record.section.startswith("agent_5.validation."):
        return _slug(record.section.removeprefix("agent_5.validation."))
    return "implementation_validation_" + _slug(_ambiguity_text(record.question))


def _agent_5_umbrella_question(topic_key: str, evidence_refs: list[str]) -> str:
    label = topic_key.replace("_", " ")
    scope = _source_scope(evidence_refs)
    if scope:
        return f"Confirm how to resolve the Agent 5 implementation validation topic '{label}' for {scope}."
    return f"Confirm how to resolve the Agent 5 implementation validation topic '{label}'."


def _agent_5_group_notes(raw_questions: list[str]) -> str:
    visible = raw_questions[:12]
    suffix = ""
    if len(raw_questions) > len(visible):
        suffix = f" | ... and {len(raw_questions) - len(visible)} more raw validation findings"
    return "Grouped Agent 5 implementation questions: " + " | ".join(visible) + suffix
def _is_early_human_gateway_question(record: OpenQuestionRecord) -> bool:
    return record.source_agent in {AgentName.AGENT_1, AgentName.AGENT_2} and record.review_phase is None


def _early_record_topic_key(record: OpenQuestionRecord) -> str:
    prefix = "human_gateway.open_questions."
    if record.section and record.section.startswith(prefix):
        return record.section.removeprefix(prefix)
    return _early_question_topic_key(record.question)
def _early_question_topic_key(question: str) -> str:
    text = _normalised_question(question)
    for topic_key, _label, patterns in _EARLY_QUESTION_TOPIC_RULES:
        if any(pattern in text for pattern in patterns):
            return topic_key
    return "source_ambiguity_" + _slug(_ambiguity_text(question))


def _early_topic_label(topic_key: str) -> str:
    for candidate_key, label, _patterns in _EARLY_QUESTION_TOPIC_RULES:
        if candidate_key == topic_key:
            return label
    return "source ambiguity"


def _early_umbrella_question(topic_key: str, evidence_refs: list[str]) -> str:
    label = _early_topic_label(topic_key)
    scope = _source_scope(evidence_refs)
    if scope:
        return f"Confirm the {label} assumptions for {scope}."
    return f"Confirm the {label} assumptions found during source analysis and documentation."
def _agent_4_record_topic_key(record: OpenQuestionRecord) -> str:
    prefix = "agent_4.architecture_questions."
    if record.section and record.section.startswith(prefix):
        topic_key = record.section.removeprefix(prefix)
        if not topic_key.startswith("architecture_decision_"):
            return topic_key
    return _agent_4_question_topic_key(record.question)
def _agent_4_question_topic_key(question: str) -> str:
    text = _normalised_question(question)
    for topic_key, _label, patterns in _AGENT_4_TOPIC_RULES:
        if any(pattern in text for pattern in patterns):
            return topic_key
    return "architecture_decision_" + _slug(_ambiguity_text(question))


def _agent_4_topic_label(topic_key: str) -> str:
    for candidate_key, label, _patterns in _AGENT_4_TOPIC_RULES:
        if candidate_key == topic_key:
            return label
    return "architecture decision"


def _agent_4_umbrella_question(topic_key: str, evidence_refs: list[str]) -> str:
    label = _agent_4_topic_label(topic_key)
    scope = _source_scope(evidence_refs)
    if scope:
        return f"Confirm the {label} for {scope}."
    return f"Confirm the {label} for the affected Agent 4 implementation units."


def _source_scope(evidence_refs: list[str]) -> str:
    if not evidence_refs:
        return ""
    if len(evidence_refs) <= 8:
        return "affected source jobs: " + ", ".join(evidence_refs)
    visible_refs = ", ".join(evidence_refs[:8])
    return f"affected source jobs: {visible_refs}, and {len(evidence_refs) - 8} more"


def _raw_group_questions(record: OpenQuestionRecord) -> list[str]:
    if record.notes and record.notes.startswith(_AGENT_3_QUESTION_NOTE_PREFIX):
        raw = record.notes.removeprefix(_AGENT_3_QUESTION_NOTE_PREFIX)
        return [item.strip() for item in raw.split(" | ") if item.strip()]
    if record.notes and record.notes.startswith(_EARLY_QUESTION_NOTE_PREFIX):
        raw = record.notes.removeprefix(_EARLY_QUESTION_NOTE_PREFIX)
        return [item.strip() for item in raw.split(" | ") if item.strip()]
    if record.notes and record.notes.startswith(_AGENT_4_QUESTION_NOTE_PREFIX):
        raw = record.notes.removeprefix(_AGENT_4_QUESTION_NOTE_PREFIX)
        return [item.strip() for item in raw.split(" | ") if item.strip()]
    return [record.question]


def _agent_3_group_notes(raw_questions: list[str]) -> str:
    visible = raw_questions[:12]
    suffix = ""
    if len(raw_questions) > len(visible):
        suffix = f" | ... and {len(raw_questions) - len(visible)} more raw questions"
    return _AGENT_3_QUESTION_NOTE_PREFIX + " | ".join(visible) + suffix
def _early_group_notes(raw_questions: list[str]) -> str:
    visible = raw_questions[:12]
    suffix = ""
    if len(raw_questions) > len(visible):
        suffix = f" | ... and {len(raw_questions) - len(visible)} more raw questions"
    return _EARLY_QUESTION_NOTE_PREFIX + " | ".join(visible) + suffix


def _agent_4_group_notes(raw_questions: list[str]) -> str:
    return _AGENT_4_QUESTION_NOTE_PREFIX + " | ".join(raw_questions)


def _ambiguity_text(question: str) -> str:
    text = _normalised_question(question)
    text = re.sub(r"\b[a-z]+[_-][a-z0-9_-]+\b", "identifier", text)
    text = re.sub(r"\b[a-z]{2,}\d+[a-z0-9_-]*\b", "identifier", text)
    text = re.sub(r"\b\d+(\.\d+)?\b", "number", text)
    return text


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug or "unspecified"

def _question_priority(record: OpenQuestionRecord) -> tuple[int, int, int]:
    return (
        1 if record.blocking else 0,
        1 if record.section == "open_questions_for_sme" else 0,
        1 if record.evidence_refs else 0,
    )


def _normalised_question(question: str) -> str:
    return " ".join(question.strip().lower().split())


def _ambiguity_key(record: OpenQuestionRecord) -> str:
    text = _normalised_question(record.question)
    text = re.sub(r"\b[a-z]+[_-][a-z0-9_-]+\b", "<identifier>", text)
    text = re.sub(r"\b[a-z]{2,}\d+[a-z0-9_-]*\b", "<identifier>", text)
    text = re.sub(r"\b\d+(\.\d+)?\b", "<number>", text)
    return text


def _merge_string_lists(first: list[str], second: list[str]) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    for item in [*first, *second]:
        if item in seen:
            continue
        merged.append(item)
        seen.add(item)
    return merged


def _question_id(source: str, section: str, question: str) -> str:
    digest = hashlib.sha1(
        f"{source}|{section}|{question.strip().lower()}".encode("utf-8")
    ).hexdigest()[:12]
    return f"{source}_{digest}"


def _string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    return [text] if text else []


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
