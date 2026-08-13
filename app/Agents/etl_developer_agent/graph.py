from __future__ import annotations

import ast
import json
import re
import shutil
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from app.Agents.etl_developer_agent.generators import build_template_bundle, generate_all_artifacts
from app.Agents.etl_developer_agent.contract_validator import validate_build_contract
from app.Agents.etl_developer_agent.contract_audit import write_contract_audit_report
from app.Agents.etl_developer_agent.ir_repair_planner import (
    resolve_ir_ambiguities,
)
from app.Agents.etl_developer_agent.llm_client import (
    DEFAULT_AGENT5_MODEL,
    Agent5LLMError,
    OpenAIArtifactGenerator,
    OpenAIArtifactCoverageAuditor,
    OpenAIPipelineArtifactEnhancer,
    OpenAIIrPatchPlanner,
    OpenAIInputSynthesizer,
    should_use_openai,
)
from app.Agents.etl_developer_agent.migration_ir import build_pipeline_migration_ir
from app.Agents.etl_developer_agent.models import (
    Agent5InputBundle,
    Agent5RunResult,
    Agent5State,
    Agent5Status,
    ArtifactRef,
    BuildContract,
    GeneratedArtifactBundle,
    LLMConfig,
    RunPaths,
    SourceDocument,
    UploadedMockFile,
    ValidationResult,
    ValidationSeverity,
)
from app.Agents.etl_developer_agent.source_context import (
    build_source_context,
    context_documents,
    enrich_contract_with_source_context,
)
from app.Agents.etl_developer_agent.validator import (
    gate_blocking_failures,
    quality_gate,
    validate_generated_artifacts,
    validate_manifest_refs,
)
from app.observability import set_span_attributes


PROMPT_VERSION = "agent5_artifact_generation_v3"
QUALITY_GATE_POLICY_VERSION = "agent5_quality_gate_v3"


class Agent5InputError(ValueError):
    """Raised when the uploaded Agent 5 mock input is not usable."""


class Agent5GraphState(TypedDict, total=False):
    files: list[UploadedMockFile]
    requested_run_id: str | None
    repo_path: str | None
    source_run_id: str
    output_root: str
    status_callback: Callable[..., Any] | None
    safe_run_id: str
    pipeline_id: str
    upstream_documents: list[SourceDocument]
    input_bundle: Agent5InputBundle
    paths: RunPaths
    input_refs: list[str]
    source_context: dict[str, Any]
    source_context_refs: list[str]
    agent_state: Agent5State
    contract: BuildContract
    artifact_bundle: GeneratedArtifactBundle
    artifacts: list[ArtifactRef]
    validation_results: list[ValidationResult]
    contract_validation_results: list[ValidationResult]
    manifest_ref: str
    manifest_results: list[ValidationResult]
    all_results: list[ValidationResult]
    gate: str
    recommended_action: str
    report_ref: str
    summary_ref: str
    attempts_used: int
    repair_history: list[dict[str, Any]]
    ir_repair_attempts: int
    ir_repair_history: list[dict[str, Any]]
    ir_repair_attempt_models: list[Any]
    seen_ir_failure_keys: list[str]
    unresolved_contract_failures: list[ValidationResult]
    escalated_pipeline_ids: set[str]
    review_queue_ref: str | None
    contract_audit_ref: str | None
    pipeline_status: list[dict[str, Any]]
    original_contract: BuildContract
    repair_plan: dict[str, Any]
    semantic_enhancement_history: list[dict[str, Any]]
    parent_run_id: str
    previous_manifest: dict[str, Any]
    previous_report: dict[str, Any]
    result: Agent5RunResult


def run_agent5_graph(
    files: list[UploadedMockFile],
    run_id: str | None = None,
    *,
    repo_path: str | None = None,
    output_root: Path | str = "agent5_runs",
    status_callback: Callable[..., Any] | None = None,
) -> Agent5RunResult:
    graph = build_agent5_graph()
    final_state = graph.invoke(
        {
            "files": files,
            "requested_run_id": run_id,
            "repo_path": repo_path,
            "output_root": str(output_root),
            "status_callback": status_callback,
            "repair_history": [],
            "ir_repair_history": [],
            "seen_ir_failure_keys": [],
            "ir_repair_attempts": 0,
        }
    )
    return final_state["result"]


def run_agent5_repair_graph(
    source_run_id: str,
    repair_run_id: str | None = None,
    *,
    output_root: Path | str = "agent5_runs",
    status_callback: Callable[..., Any] | None = None,
) -> Agent5RunResult:
    graph = build_agent5_repair_graph()
    final_state = graph.invoke(
        {
            "source_run_id": source_run_id,
            "requested_run_id": repair_run_id,
            "output_root": str(output_root),
            "status_callback": status_callback,
            "repair_history": [],
        }
    )
    return final_state["result"]


def build_agent5_graph():
    workflow = StateGraph(Agent5GraphState)
    workflow.add_node("initialize_run", initialize_run_node)
    workflow.add_node("load_input", load_input_node)
    workflow.add_node("create_run_structure", create_run_structure_node)
    workflow.add_node("build_source_indexes", build_source_indexes_node)
    workflow.add_node("freeze_contract", freeze_contract_node)
    workflow.add_node("build_job_evidence", build_job_evidence_node)
    workflow.add_node("validate_contract", validate_contract_node)
    workflow.add_node("resolve_ir_ambiguity", resolve_ir_ambiguity_node)
    workflow.add_node("generate_artifacts", generate_artifacts_node)
    workflow.add_node("enhance_artifacts", enhance_artifacts_node)
    workflow.add_node("validate_artifacts", validate_artifacts_node)
    workflow.add_node("plan_repair", plan_repair_node)
    workflow.add_node("repair_artifacts", repair_artifacts_node)
    workflow.add_node("write_outputs", write_outputs_node)
    workflow.add_node("build_result", build_result_node)

    workflow.add_edge(START, "initialize_run")
    workflow.add_edge("initialize_run", "load_input")
    workflow.add_edge("load_input", "create_run_structure")
    workflow.add_edge("create_run_structure", "build_source_indexes")
    workflow.add_edge("build_source_indexes", "freeze_contract")
    workflow.add_edge("freeze_contract", "build_job_evidence")
    workflow.add_edge("build_job_evidence", "validate_contract")
    workflow.add_conditional_edges(
        "validate_contract",
        should_generate_or_resolve_contract,
        {
            "generate": "generate_artifacts",
            "resolve_ir": "resolve_ir_ambiguity",
        },
    )
    workflow.add_conditional_edges(
        "resolve_ir_ambiguity",
        should_validate_or_generate_after_ir,
        {
            "validate_contract": "validate_contract",
            "generate": "generate_artifacts",
        },
    )
    workflow.add_edge("generate_artifacts", "enhance_artifacts")
    workflow.add_edge("enhance_artifacts", "validate_artifacts")
    workflow.add_conditional_edges(
        "validate_artifacts",
        should_repair_or_publish,
        {
            "repair": "plan_repair",
            "publish": "write_outputs",
        },
    )
    workflow.add_edge("plan_repair", "repair_artifacts")
    workflow.add_edge("repair_artifacts", "validate_artifacts")
    workflow.add_edge("write_outputs", "build_result")
    workflow.add_edge("build_result", END)
    return workflow.compile()


def build_agent5_repair_graph():
    workflow = StateGraph(Agent5GraphState)
    workflow.add_node("initialize_repair", initialize_repair_node)
    workflow.add_node("load_previous_run", load_previous_run_node)
    workflow.add_node("create_repair_run_structure", create_repair_run_structure_node)
    workflow.add_node("restore_previous_context", restore_previous_context_node)
    workflow.add_node("plan_repair", plan_repair_node)
    workflow.add_node("repair_artifacts", repair_artifacts_node)
    workflow.add_node("validate_artifacts", validate_artifacts_node)
    workflow.add_node("write_outputs", write_outputs_node)
    workflow.add_node("build_result", build_result_node)

    workflow.add_edge(START, "initialize_repair")
    workflow.add_edge("initialize_repair", "load_previous_run")
    workflow.add_edge("load_previous_run", "create_repair_run_structure")
    workflow.add_edge("create_repair_run_structure", "restore_previous_context")
    workflow.add_edge("restore_previous_context", "validate_artifacts")
    workflow.add_edge("plan_repair", "repair_artifacts")
    workflow.add_edge("repair_artifacts", "validate_artifacts")
    workflow.add_conditional_edges(
        "validate_artifacts",
        should_repair_or_publish,
        {
            "repair": "plan_repair",
            "publish": "write_outputs",
        },
    )
    workflow.add_edge("write_outputs", "build_result")
    workflow.add_edge("build_result", END)
    return workflow.compile()


def initialize_run_node(state: Agent5GraphState) -> Agent5GraphState:
    requested_run_id = state.get("requested_run_id")
    safe_run_id = _safe_identifier(requested_run_id) if requested_run_id else _new_run_id()
    _emit_status(
        state,
        safe_run_id,
        status="RUNNING",
        stage=Agent5Status.INITIALISED.value,
        message="Agent 5 LangGraph run initialized",
        generation_attempts=0,
        max_generation_attempts=_max_generation_attempts(),
    )
    return {"safe_run_id": safe_run_id, "attempts_used": 0, "repair_history": []}


def initialize_repair_node(state: Agent5GraphState) -> Agent5GraphState:
    source_run_id = _safe_identifier(state["source_run_id"])
    requested_run_id = state.get("requested_run_id")
    safe_run_id = _safe_identifier(requested_run_id) if requested_run_id else _next_repair_run_id(
        Path(state["output_root"]),
        source_run_id,
    )
    _emit_status(
        state,
        safe_run_id,
        status="RUNNING",
        stage="INITIALISED",
        message=f"Agent 5 repair run initialized from source run {source_run_id}",
        generation_attempts=0,
        max_generation_attempts=_max_generation_attempts(),
    )
    return {
        "safe_run_id": safe_run_id,
        "source_run_id": source_run_id,
        "parent_run_id": source_run_id,
        "attempts_used": 0,
        "repair_history": [],
    }


def load_previous_run_node(state: Agent5GraphState) -> Agent5GraphState:
    source_run_id = state["source_run_id"]
    source_root = Path(state["output_root"]) / source_run_id
    manifest_path = source_root / "output" / "manifest" / "agent5_manifest.json"
    report_path = source_root / "output" / "docs" / "json" / "agent5_validation_report.json"
    if not manifest_path.is_file():
        raise Agent5InputError(f"Previous Agent 5 manifest not found for run_id={source_run_id}")
    if not report_path.is_file():
        raise Agent5InputError(f"Previous Agent 5 validation report not found for run_id={source_run_id}")

    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage="LOADING_PREVIOUS_RUN",
        message="Loading previous Agent 5 manifest, validation report, and generated artifacts",
    )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report = json.loads(report_path.read_text(encoding="utf-8"))
    failed_results = [
        ValidationResult.model_validate(item)
        for item in report.get("results", manifest.get("validation_results", []))
        if item.get("status") == "FAIL"
    ]
    if not failed_results:
        raise Agent5InputError(f"Previous Agent 5 run {source_run_id} has no failed validation checks to repair")
    return {
        "previous_manifest": manifest,
        "previous_report": report,
        "validation_results": failed_results,
    }


def create_repair_run_structure_node(state: Agent5GraphState) -> Agent5GraphState:
    paths = _create_run_structure(Path(state["output_root"]), state["safe_run_id"])
    source_input_dir = Path(state["output_root"]) / state["source_run_id"] / "input"
    input_refs = _copy_previous_inputs(source_input_dir, paths.input_dir)
    return {"paths": paths, "input_refs": input_refs}


def restore_previous_context_node(state: Agent5GraphState) -> Agent5GraphState:
    manifest = state["previous_manifest"]
    previous_contract = BuildContract.model_validate(manifest["build_contract"])
    recovered_pipelines = previous_contract.pipelines or _extract_pipelines_from_documents(previous_contract.upstream_documents)
    llm_config = LLMConfig(
        enabled=should_use_openai(),
        provider="openai" if should_use_openai() else "template",
        model=_agent5_model(),
        repair_attempts=_max_repair_attempts(),
    )
    contract = previous_contract.model_copy(
        update={
            "run_id": state["safe_run_id"],
            "output_root": state["paths"].output_dir.as_posix(),
            "llm_config": llm_config,
            "pipelines": recovered_pipelines,
        },
        deep=True,
    )
    input_bundle = _input_bundle_from_contract(contract)
    artifact_bundle = _load_artifact_bundle_from_manifest(manifest, previous_contract)
    agent_state = Agent5State(
        run_id=state["safe_run_id"],
        status=Agent5Status.FREEZING_CONTRACT,
        input_bundle=input_bundle,
        build_contract=contract,
        input_refs=state["input_refs"],
        final_output_dir=state["paths"].output_dir.as_posix(),
    )
    artifacts = generate_all_artifacts(contract, state["paths"], artifact_bundle)
    agent_state.generated_artifacts = artifacts
    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage="RESTORING_PREVIOUS_OUTPUT",
        message="Previous failed artifacts restored as repair context",
        output_root=state["paths"].output_dir.as_posix(),
        max_generation_attempts=contract.llm_config.repair_attempts,
        failed_checks=[result.check_name for result in state["validation_results"] if result.status == "FAIL"],
    )
    return {
        "contract": contract,
        "input_bundle": input_bundle,
        "pipeline_id": contract.pipeline_id,
        "artifact_bundle": artifact_bundle,
        "artifacts": artifacts,
        "agent_state": agent_state,
        "attempts_used": 0,
    }


def load_input_node(state: Agent5GraphState) -> Agent5GraphState:
    safe_run_id = state["safe_run_id"]
    _emit_status(
        state,
        safe_run_id,
        status="RUNNING",
        stage=Agent5Status.VALIDATING_INPUT.value,
        message="Loading uploaded files and building Agent 5 input context",
    )
    files = state["files"]
    upstream_documents = _load_upstream_documents(files)
    input_bundle = _load_input_bundle(files, upstream_documents)
    input_bundle.upstream_documents = upstream_documents
    pipeline_id = (_safe_portfolio_identifier(input_bundle.pipeline_id) if input_bundle.source.get("type") == "upstream_fixed_structure" else _safe_identifier(input_bundle.pipeline_id))
    return {
        "upstream_documents": upstream_documents,
        "input_bundle": input_bundle,
        "pipeline_id": pipeline_id,
    }


def create_run_structure_node(state: Agent5GraphState) -> Agent5GraphState:
    paths = _create_run_structure(Path(state["output_root"]), state["safe_run_id"])
    input_refs = _persist_inputs(state["files"], paths.input_dir)
    agent_state = Agent5State(
        run_id=state["safe_run_id"],
        status=Agent5Status.VALIDATING_INPUT,
        input_bundle=state["input_bundle"],
        input_refs=input_refs,
        final_output_dir=paths.output_dir.as_posix(),
    )
    return {"paths": paths, "input_refs": input_refs, "agent_state": agent_state}


def build_source_indexes_node(state: Agent5GraphState) -> Agent5GraphState:
    repo_path = (state.get("repo_path") or "").strip()
    if not repo_path:
        return {"source_context": {}, "source_context_refs": []}

    resolved_repo_path = _resolve_local_repo_path(repo_path)
    context_dir = state["paths"].output_dir / "agent5_context"
    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage="BUILDING_SOURCE_CONTEXT",
        message="Indexing local source folder into compact Agent 5 evidence catalogs",
        output_root=state["paths"].output_dir.as_posix(),
    )
    try:
        source_context = build_source_context(resolved_repo_path, context_dir)
    except ValueError as exc:
        raise Agent5InputError(str(exc)) from exc

    source_docs = context_documents(source_context)
    upstream_documents = [*state.get("upstream_documents", []), *source_docs]
    input_bundle = state["input_bundle"].model_copy(
        update={"upstream_documents": upstream_documents},
        deep=True,
    )
    refs = list(source_context.get("refs", {}).values())
    return {
        "source_context": source_context,
        "source_context_refs": refs,
        "upstream_documents": upstream_documents,
        "input_bundle": input_bundle,
        "input_refs": [*state.get("input_refs", []), *refs],
    }


def freeze_contract_node(state: Agent5GraphState) -> Agent5GraphState:
    contract = _build_contract(state["input_bundle"], state["safe_run_id"], state["pipeline_id"], state["paths"])
    agent_state = state["agent_state"]
    agent_state.status = Agent5Status.FREEZING_CONTRACT
    agent_state.build_contract = contract
    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage=Agent5Status.FREEZING_CONTRACT.value,
        message="Build contract frozen with canonical deployment settings",
        output_root=state["paths"].output_dir.as_posix(),
        max_generation_attempts=contract.llm_config.repair_attempts,
    )
    return {"contract": contract, "original_contract": contract, "agent_state": agent_state}


def build_job_evidence_node(state: Agent5GraphState) -> Agent5GraphState:
    source_context = state.get("source_context") or {}
    if not source_context:
        return {}

    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage="BUILDING_JOB_EVIDENCE",
        message="Attaching source-evidence packs and implementation IR to each frozen pipeline",
        output_root=state["paths"].output_dir.as_posix(),
    )
    contract, refs = enrich_contract_with_source_context(
        state["contract"],
        source_context,
        state["paths"].output_dir / "agent5_context",
    )
    deduped_pipelines = _dedupe_pipeline_contracts(contract.pipelines, contract.pipeline_id)
    if len(deduped_pipelines) != len(contract.pipelines):
        contract = contract.model_copy(
            update={
                "pipelines": deduped_pipelines,
                "contract_history": [
                    *contract.contract_history,
                    {
                        "event": "source_context_pipeline_deduped",
                        "before_count": len(contract.pipelines),
                        "after_count": len(deduped_pipelines),
                    },
                ],
            },
            deep=True,
        )
    agent_state = state["agent_state"]
    agent_state.build_contract = contract
    input_bundle = state["input_bundle"].model_copy(
        update={"upstream_documents": contract.upstream_documents, "pipelines": contract.pipelines},
        deep=True,
    )
    return {
        "contract": contract,
        "original_contract": contract,
        "agent_state": agent_state,
        "input_bundle": input_bundle,
        "upstream_documents": contract.upstream_documents,
        "input_refs": [*state.get("input_refs", []), *refs],
        "source_context_refs": [*state.get("source_context_refs", []), *refs],
    }


def validate_contract_node(state: Agent5GraphState) -> Agent5GraphState:
    contract = state["contract"]
    agent_state = state["agent_state"]
    agent_state.status = Agent5Status.VALIDATING_INPUT
    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage="VALIDATING_CONTRACT",
        message="Running pre-generation semantic validation on the frozen build contract",
        generation_attempts=state.get("attempts_used", 0),
    )
    validation_results = validate_build_contract(contract)
    return {
        "agent_state": agent_state,
        "validation_results": validation_results,
        "contract_validation_results": validation_results,
        "artifacts": [],
    }


def should_generate_or_resolve_contract(state: Agent5GraphState) -> str:
    return "resolve_ir" if _has_blocking_contract_failures(state["validation_results"]) else "generate"


def resolve_ir_ambiguity_node(state: Agent5GraphState) -> Agent5GraphState:
    attempt_number = state.get("ir_repair_attempts", 0) + 1
    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage="RESOLVING_IR_AMBIGUITY",
        message="Resolving strict pre-generation contract failures at the IR level",
        generation_attempts=state.get("attempts_used", 0),
        failed_checks=[result.check_name for result in state["validation_results"] if result.status == "FAIL"],
    )
    result = resolve_ir_ambiguities(
        state["contract"],
        state["validation_results"],
        attempt_number=attempt_number,
        seen_failure_keys=set(state.get("seen_ir_failure_keys", [])),
        llm_patch_planner=_llm_ir_patch_planner() if _should_use_llm_ir_patch_planner() else None,
    )
    repair_history = [
        *state.get("ir_repair_history", []),
        *[attempt.model_dump(by_alias=True) for attempt in result.repair_attempts],
    ]
    seen_keys = {
        *state.get("seen_ir_failure_keys", []),
        *[attempt.failure_key for attempt in result.repair_attempts],
    }
    return {
        "contract": result.contract,
        "ir_repair_attempts": attempt_number,
        "ir_repair_history": repair_history,
        "ir_repair_attempt_models": [
            *state.get("ir_repair_attempt_models", []),
            *result.repair_attempts,
        ],
        "seen_ir_failure_keys": sorted(seen_keys),
        "unresolved_contract_failures": result.unresolved_failures,
        "escalated_pipeline_ids": set(),
        "validation_results": [] if result.patch_applied or result.unresolved_failures else result.unresolved_failures,
    }


def should_validate_or_generate_after_ir(state: Agent5GraphState) -> str:
    if state.get("unresolved_contract_failures"):
        return "generate"
    if state.get("ir_repair_attempts", 0) >= _max_ir_repair_attempts():
        return "generate"
    return "validate_contract"


def generate_artifacts_node(state: Agent5GraphState) -> Agent5GraphState:
    attempts_used = 1
    contract = state["contract"]
    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage=Agent5Status.GENERATING.value,
        message="Generating initial PySpark, DAG, Terraform, tests, and documentation artifacts",
        generation_attempts=attempts_used,
    )
    agent_state = state["agent_state"]
    agent_state.status = Agent5Status.GENERATING
    artifact_bundle = _generate_artifact_bundle(contract)
    artifacts = generate_all_artifacts(contract, state["paths"], artifact_bundle)
    agent_state.generated_artifacts = artifacts
    return {
        "agent_state": agent_state,
        "artifact_bundle": artifact_bundle,
        "artifacts": artifacts,
        "attempts_used": attempts_used,
    }


def enhance_artifacts_node(state: Agent5GraphState) -> Agent5GraphState:
    contract = state["contract"]
    if not _should_run_semantic_enhancement(contract):
        return {"semantic_enhancement_history": state.get("semantic_enhancement_history", [])}

    rounds = _semantic_enhancement_rounds()
    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage="ENHANCING_ARTIFACTS",
        message=f"Running per-pipeline semantic code enhancement for {rounds} round(s)",
        generation_attempts=state.get("attempts_used", 1),
    )
    enhancer = OpenAIPipelineArtifactEnhancer(model=contract.llm_config.model)
    bundle = _artifact_bundle_from_written_artifacts(contract, state["artifacts"])
    history = list(state.get("semantic_enhancement_history", []))
    artifacts = state["artifacts"]

    for round_number in range(1, rounds + 1):
        pipelines = _artifact_contract_pipelines(contract)
        round_history: list[dict[str, Any]] = []
        pending_results: list[tuple[dict[str, Any], Any | None, str | None]] = []
        with ThreadPoolExecutor(max_workers=_semantic_enhancement_workers()) as executor:
            futures = {
                executor.submit(
                    _enhance_single_pipeline,
                    enhancer,
                    contract,
                    pipeline,
                    bundle,
                    round_number,
                ): pipeline
                for pipeline in pipelines
            }
            for future in as_completed(futures):
                pipeline = futures[future]
                pipeline_id = str(pipeline.get("pipeline_id") or contract.pipeline_id)
                try:
                    pending_results.append((pipeline, future.result(), None))
                except Agent5LLMError as exc:
                    pending_results.append((pipeline, None, str(exc)))
                except Exception as exc:
                    pending_results.append((pipeline, None, f"Unexpected enhancement error: {exc}"))

        for pipeline, enhancement, error in sorted(
            pending_results,
            key=lambda item: str(item[0].get("pipeline_id") or contract.pipeline_id),
        ):
            pipeline_id = str(pipeline.get("pipeline_id") or contract.pipeline_id)
            if error or enhancement is None:
                round_history.append(
                    {
                        "pipeline_id": pipeline_id,
                        "round": round_number,
                        "status": "SKIPPED",
                        "reason": error or "No enhancement returned",
                    }
                )
                continue

            if enhancement.pipeline_id != pipeline_id:
                round_history.append(
                    {
                        "pipeline_id": pipeline_id,
                        "round": round_number,
                        "status": "SKIPPED",
                        "reason": f"Enhancement returned pipeline_id {enhancement.pipeline_id!r}",
                    }
                )
                continue

            accepted, reason = _apply_pipeline_enhancement(bundle, pipeline, enhancement)
            round_history.append(
                {
                    "pipeline_id": pipeline_id,
                    "round": round_number,
                    "status": "APPLIED" if accepted else "SKIPPED",
                    "confidence": enhancement.confidence,
                    "notes": enhancement.semantic_coverage_notes,
                    "reason": reason,
                }
            )

        artifacts = generate_all_artifacts(contract, state["paths"], bundle)
        bundle = _artifact_bundle_from_written_artifacts(contract, artifacts)
        history.append({"round": round_number, "pipelines": round_history})

    agent_state = state["agent_state"]
    agent_state.generated_artifacts = artifacts
    return {
        "artifact_bundle": bundle,
        "artifacts": artifacts,
        "agent_state": agent_state,
        "semantic_enhancement_history": history,
    }


def _enhance_single_pipeline(
    enhancer: OpenAIPipelineArtifactEnhancer,
    contract: BuildContract,
    pipeline: dict[str, Any],
    bundle: GeneratedArtifactBundle,
    round_number: int,
) -> Any:
    pipeline_id = str(pipeline.get("pipeline_id") or contract.pipeline_id)
    filenames = _pipeline_artifact_filenames(pipeline_id)
    return enhancer.enhance(
        contract=contract,
        pipeline=pipeline,
        pyspark_job=bundle.pyspark_jobs.get(filenames["pyspark"], bundle.pyspark_job),
        airflow_dag=bundle.airflow_dags.get(filenames["dag"], bundle.airflow_dag),
        pytest_tests=bundle.pytest_files.get(filenames["pytest"], bundle.pytest_tests),
        round_number=round_number,
    )


def validate_artifacts_node(state: Agent5GraphState) -> Agent5GraphState:
    agent_state = state["agent_state"]
    agent_state.status = Agent5Status.VALIDATING_OUTPUT
    output_root = state["paths"].output_dir.as_posix()
    artifacts = state.get("artifacts", [])
    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage=Agent5Status.VALIDATING_OUTPUT.value,
        message="Running structural and semantic quality gate validation",
        generation_attempts=state["attempts_used"],
        output_root=output_root,
        artifact_count=len(artifacts),
    )
    contract_results = [
        result
        for result in state.get("validation_results", [])
        if result.path == "build_contract"
    ]
    validation_started = time.perf_counter()
    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage=Agent5Status.VALIDATING_OUTPUT.value,
        message="Running deterministic generated-artifact validation",
        generation_attempts=state["attempts_used"],
        output_root=output_root,
        artifact_count=len(artifacts),
    )
    generated_validation_results = validate_generated_artifacts(
        state["contract"],
        state["paths"].output_dir,
        artifacts,
    )
    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage=Agent5Status.VALIDATING_OUTPUT.value,
        message="Deterministic generated-artifact validation completed",
        generation_attempts=state["attempts_used"],
        output_root=output_root,
        validation_result_count=len(generated_validation_results),
        failed_check_count=len([result for result in generated_validation_results if result.status == "FAIL"]),
        duration_ms=int((time.perf_counter() - validation_started) * 1000),
    )
    validation_results = [
        *contract_results,
        *generated_validation_results,
    ]
    llm_started = time.perf_counter()
    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage=Agent5Status.VALIDATING_OUTPUT.value,
        message="Running optional LLM artifact coverage audit",
        generation_attempts=state["attempts_used"],
        output_root=output_root,
        artifact_count=len(artifacts),
        llm_enabled=state["contract"].llm_config.enabled,
        llm_coverage_audit_enabled=_llm_coverage_audit_enabled(),
    )
    llm_results = _llm_artifact_coverage_results(
        state["contract"],
        state["paths"].output_dir,
        artifacts,
    )
    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage=Agent5Status.VALIDATING_OUTPUT.value,
        message="Optional LLM artifact coverage audit completed",
        generation_attempts=state["attempts_used"],
        output_root=output_root,
        validation_result_count=len(llm_results),
        failed_check_count=len([result for result in llm_results if result.status == "FAIL"]),
        duration_ms=int((time.perf_counter() - llm_started) * 1000),
    )
    validation_results.extend(llm_results)
    return {"agent_state": agent_state, "validation_results": validation_results}


def should_repair_or_publish(state: Agent5GraphState) -> str:
    if (
        quality_gate(state["validation_results"]) == "FAIL"
        and state["contract"].llm_config.enabled
        and state["attempts_used"] < state["contract"].llm_config.repair_attempts
    ):
        return "repair"
    return "publish"


def plan_repair_node(state: Agent5GraphState) -> Agent5GraphState:
    attempts_used = state["attempts_used"] + 1
    repair_plan = _build_repair_plan(state["validation_results"], attempts_used)
    repair_history = [*state.get("repair_history", []), repair_plan]
    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage="REPAIRING_OUTPUT",
        message="Repairing generated artifacts using targeted validation failures",
        generation_attempts=attempts_used,
        failed_checks=repair_plan["failed_checks"],
    )
    return {
        "attempts_used": attempts_used,
        "repair_plan": repair_plan,
        "repair_history": repair_history,
    }


def repair_artifacts_node(state: Agent5GraphState) -> Agent5GraphState:
    contract = state["contract"]
    artifact_bundle = _repair_artifact_bundle(
        contract,
        state["artifact_bundle"],
        state["validation_results"],
        state["repair_plan"],
        state["attempts_used"],
    )
    artifacts = generate_all_artifacts(contract, state["paths"], artifact_bundle)
    agent_state = state["agent_state"]
    agent_state.generated_artifacts = artifacts
    _emit_status(
        state,
        state["safe_run_id"],
        status="RUNNING",
        stage=Agent5Status.VALIDATING_OUTPUT.value,
        message="Re-validating repaired generated artifacts",
        generation_attempts=state["attempts_used"],
    )
    return {"artifact_bundle": artifact_bundle, "artifacts": artifacts, "agent_state": agent_state}


def write_outputs_node(state: Agent5GraphState) -> Agent5GraphState:
    paths = state["paths"]
    agent_state = state["agent_state"]
    attempts_used = state["attempts_used"]
    repair_history = state.get("repair_history", [])
    parent_run_id = state.get("parent_run_id")
    original_contract = state.get("original_contract", state["contract"])
    review_queue_ref = state.get("review_queue_ref")
    contract_audit_ref = state.get("contract_audit_ref")
    if not contract_audit_ref:
        contract_audit_ref = write_contract_audit_report(
            run_id=state["safe_run_id"],
            output_dir=paths.output_dir,
            contract=original_contract,
            failures=state.get("contract_validation_results", []),
            repair_attempts=state.get("ir_repair_attempt_models", []),
        )
    pipeline_status = build_pipeline_status(
        original_contract,
        state.get("artifacts", []),
        set(state.get("escalated_pipeline_ids", set())),
        review_queue_ref,
    )
    manifest_ref = _write_manifest(
        agent_state,
        paths,
        state["validation_results"],
        "PENDING",
        attempts_used,
        repair_history=repair_history,
        parent_run_id=parent_run_id,
        pipeline_status=pipeline_status,
        review_queue_ref=review_queue_ref,
        contract_audit_ref=contract_audit_ref,
        ir_repair_history=state.get("ir_repair_history", []),
        semantic_enhancement_history=state.get("semantic_enhancement_history", []),
        source_context_refs=state.get("source_context_refs", []),
        original_contract=original_contract,
    )
    manifest_results = validate_manifest_refs(Path(manifest_ref), state["artifacts"])
    all_results = state["validation_results"] + manifest_results
    gate = quality_gate(all_results)
    recommended_action = _recommended_action(all_results, gate)
    report_ref = _write_validation_report(paths, all_results, gate, recommended_action, repair_history)
    summary_ref = _write_summary(paths, agent_state, all_results, gate, recommended_action, repair_history)

    agent_state.validation_results = all_results
    agent_state.manifest_ref = manifest_ref
    agent_state.status = Agent5Status.PUBLISHED if gate == "PASS" else Agent5Status.FAILED
    _emit_status(
        state,
        state["safe_run_id"],
        status=agent_state.status.value,
        stage=agent_state.status.value,
        message="Agent 5 run completed" if gate == "PASS" else "Agent 5 run failed quality gate",
        quality_gate=gate,
        recommended_action=recommended_action,
        generation_attempts=attempts_used,
        output_root=paths.output_dir.as_posix(),
        manifest_ref=manifest_ref,
        validation_report_ref=report_ref,
        summary_ref=summary_ref,
        failed_checks=[result.check_name for result in all_results if result.status == "FAIL"],
    )
    manifest_ref = _write_manifest(
        agent_state,
        paths,
        all_results,
        gate,
        attempts_used,
        recommended_action,
        repair_history,
        parent_run_id,
        pipeline_status=pipeline_status,
        review_queue_ref=review_queue_ref,
        contract_audit_ref=contract_audit_ref,
        ir_repair_history=state.get("ir_repair_history", []),
        semantic_enhancement_history=state.get("semantic_enhancement_history", []),
        source_context_refs=state.get("source_context_refs", []),
        original_contract=original_contract,
    )
    set_span_attributes(
        **{
            "agent5.run_id": state["safe_run_id"],
            "agent5.quality_gate": gate,
            "agent5.artifact_count": len(state["artifacts"]),
            "agent5.llm_enabled": state["contract"].llm_config.enabled,
            "agent5.llm_model": state["contract"].llm_config.model,
            "agent5.generation_attempts": attempts_used,
            "agent5.graph": "langgraph",
        }
    )
    return {
        "agent_state": agent_state,
        "manifest_ref": manifest_ref,
        "manifest_results": manifest_results,
        "all_results": all_results,
        "gate": gate,
        "recommended_action": recommended_action,
        "report_ref": report_ref,
        "summary_ref": summary_ref,
        "review_queue_ref": review_queue_ref,
        "contract_audit_ref": contract_audit_ref,
        "pipeline_status": pipeline_status,
    }


def build_result_node(state: Agent5GraphState) -> Agent5GraphState:
    gate = state["gate"]
    result = Agent5RunResult(
        run_id=state["safe_run_id"],
        status="PUBLISHED" if gate == "PASS" else "FAILED",
        quality_gate=gate,  # type: ignore[arg-type]
        output_root=state["paths"].output_dir.as_posix(),
        manifest_ref=state["manifest_ref"],
        validation_report_ref=state["report_ref"],
        summary_ref=state["summary_ref"],
        artifacts=state["artifacts"],
        recommended_action=state["recommended_action"],  # type: ignore[arg-type]
    )
    return {"result": result}


def _emit_status(
    state: Agent5GraphState,
    run_id: str,
    *,
    status: str,
    stage: str,
    message: str,
    **metadata: Any,
) -> None:
    status_callback = state.get("status_callback")
    if not status_callback:
        return
    status_callback(run_id, status=status, stage=stage, message=message, **metadata)


def _load_input_bundle(files: list[UploadedMockFile], upstream_documents: list[SourceDocument]) -> Agent5InputBundle:
    if not files:
        raise Agent5InputError("At least one uploaded mock input file is required")

    json_files = [file for file in files if file.filename.lower().endswith(".json")]

    errors: list[str] = []
    for file in json_files:
        try:
            payload = json.loads(file.content.decode("utf-8"))
            if _looks_like_upstream_json_document(payload):
                errors.append(f"{file.filename}: upstream JSON document, not a direct Agent 5 input bundle")
                continue
            return Agent5InputBundle.model_validate(payload)
        except (UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
            errors.append(f"{file.filename}: {exc}")

    fixed_structure_bundle = _input_bundle_from_fixed_structure_documents(upstream_documents)
    if fixed_structure_bundle:
        return fixed_structure_bundle

    if should_use_openai() and upstream_documents:
        try:
            return OpenAIInputSynthesizer(model=_agent5_model()).synthesize(upstream_documents)
        except Agent5LLMError as exc:
            if _strict_llm_mode():
                raise
            errors.append(str(exc))

    if not json_files:
        raise Agent5InputError("At least one .json file containing the Agent 5 input bundle is required")
    raise Agent5InputError("No valid Agent 5 input bundle found. " + " | ".join(errors))


def _load_upstream_documents(files: list[UploadedMockFile]) -> list[SourceDocument]:
    documents: list[SourceDocument] = []
    for file in files:
        content = _decode_text(file)
        if content is None:
            continue
        compact_context = _compact_upstream_document(file.filename, content)
        if compact_context:
            documents.append(
                SourceDocument(
                    filename=f"{file.filename}.agent5_context.json",
                    document_type="agent5_extracted_context",
                    content=json.dumps(compact_context, indent=2, sort_keys=True),
                )
            )
        documents.append(
            SourceDocument(
                filename=file.filename,
                document_type=_classify_document(file.filename, content),
                content=_truncate(content, 20000),
            )
        )
    return documents


def _looks_like_upstream_json_document(payload: object) -> bool:
    return (
        isinstance(payload, dict)
        and ("document_type" in payload or "document_id" in payload or "artifact_type" in payload)
        and not {"pipeline_id", "target_stack", "transformations"}.issubset(payload)
    )


def _input_bundle_from_fixed_structure_documents(documents: list[SourceDocument]) -> Agent5InputBundle | None:
    contexts = _json_document_payloads(documents)
    target_jobs = _fixed_target_jobs(contexts)
    if not target_jobs:
        return None

    pipeline_id = _safe_portfolio_identifier(_first_text_from_contexts(contexts, "pipeline_id") or "agent5_pipeline")
    pipeline_name = _first_text_from_contexts(contexts, "pipeline_name") or pipeline_id.replace("_", " ").title()
    transformations = _fixed_structure_transformations(contexts, target_jobs)
    quality_rules = _fixed_structure_quality_rules(contexts)
    infrastructure = _default_fixed_structure_infrastructure(pipeline_id)

    return Agent5InputBundle(
        pipeline_id=pipeline_id,
        pipeline_name=pipeline_name,
        target_stack={
            "runtime": "pyspark",
            "orchestrator": "airflow",
            "storage": "gcs",
            "warehouse": "bigquery",
            "iac": "terraform",
        },
        source={
            "type": "upstream_fixed_structure",
            "portfolio_pipeline_id": pipeline_id,
            "job_count": len(target_jobs),
            "source_inventory": _first_list_value(contexts, "source_inventory"),
        },
        target={
            "platform": "gcp_dataproc_composer_bigquery",
            "job_count": len(target_jobs),
            "target_outputs": _unique_texts(
                output for job in target_jobs for output in _as_list(job.get("target_outputs"))
            ),
        },
        transformations=transformations,
        quality_rules=quality_rules,
        orchestration={"schedule": "@daily", "retries": 2},
        infrastructure=infrastructure,
        sample_data=[],
        pipelines=[],
        upstream_documents=documents,
    )


def _fixed_structure_transformations(contexts: list[dict[str, Any]], target_jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    transformations: list[dict[str, Any]] = []
    for item in _technical_items_by_output(contexts, ["transformation_logic", "transformation_step_catalog"]):
        transformations.append(item)
    if transformations:
        return transformations[:50]

    for job in target_jobs:
        transformations.append(
            {
                "name": str(job.get("job_id") or "target_job"),
                "description": str(job.get("implementation_note") or job.get("target_component") or "Generate target PySpark job"),
                "target_outputs": _as_list(job.get("target_outputs")),
            }
        )
    return transformations


def _fixed_structure_quality_rules(contexts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rules = _technical_items_by_output(contexts, ["known_data_quality_issues", "business_constraints"])
    if rules:
        return rules[:50]
    return [
        {
            "name": "generic_fixed_structure_quality_rules",
            "description": "Apply explicit null, marker-value, and contract-specific filters in each generated PySpark job.",
        }
    ]


def _default_fixed_structure_infrastructure(pipeline_id: str) -> dict[str, Any]:
    safe_name = pipeline_id.replace("_", "-")
    dataset = _safe_bigquery_identifier(f"{pipeline_id}_curated")
    return {
        "project_id": "demo-data-platform",
        "region": "us-central1",
        "bigquery_dataset": dataset,
        "gcs_buckets": {
            "raw": f"{safe_name}-raw",
            "processed": f"{safe_name}-processed",
            "code": f"{safe_name}-code",
            "temp": f"{safe_name}-temp",
        },
        "dataproc_cluster": {
            "workers": 4,
            "worker_machine_type": "n2-standard-8",
        },
    }


def _first_text_from_contexts(contexts: list[dict[str, Any]], key: str) -> str | None:
    for context in contexts:
        value = context.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _unique_texts(values: Any) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for value in values:
        text = str(value).strip()
        if text and text.lower() not in seen:
            seen.add(text.lower())
            unique.append(text)
    return unique


def _first_text(values: Any) -> str | None:
    for value in values:
        text = str(value).strip()
        if text:
            return text
    return None


def _create_run_structure(output_root: Path, run_id: str) -> RunPaths:
    run_root = output_root / run_id
    paths = RunPaths(
        run_root=run_root,
        input_dir=run_root / "input",
        output_dir=run_root / "output",
        dags_dir=run_root / "output" / "dags",
        docs_json_dir=run_root / "output" / "docs" / "json",
        docs_readme_dir=run_root / "output" / "docs" / "readme",
        manifest_dir=run_root / "output" / "manifest",
        pyspark_dir=run_root / "output" / "pyspark",
        terraform_dir=run_root / "output" / "terraform",
        tests_dir=run_root / "output" / "tests",
    )
    for path in paths.model_dump().values():
        if isinstance(path, Path):
            path.mkdir(parents=True, exist_ok=True)
    return paths


def _persist_inputs(files: list[UploadedMockFile], input_dir: Path) -> list[str]:
    refs: list[str] = []
    for file in files:
        safe_name = _safe_filename(file.filename)
        destination = input_dir / safe_name
        destination.write_bytes(file.content)
        refs.append(destination.as_posix())
    return refs


def _resolve_local_repo_path(repo_path: str) -> Path:
    raw_path = Path(repo_path).expanduser()
    resolved = raw_path.resolve() if raw_path.is_absolute() else (Path.cwd() / raw_path).resolve()
    if not resolved.exists():
        raise Agent5InputError(f"repo_path does not exist: {repo_path}")
    if not resolved.is_dir():
        raise Agent5InputError(f"repo_path must be a local directory, not a file: {repo_path}")
    return resolved


def _copy_previous_inputs(source_input_dir: Path, target_input_dir: Path) -> list[str]:
    refs: list[str] = []
    if not source_input_dir.is_dir():
        return refs
    for source in sorted(path for path in source_input_dir.iterdir() if path.is_file()):
        destination = target_input_dir / _safe_filename(source.name)
        shutil.copy2(source, destination)
        refs.append(destination.as_posix())
    return refs


def _input_bundle_from_contract(contract: BuildContract) -> Agent5InputBundle:
    return Agent5InputBundle(
        pipeline_id=contract.pipeline_id,
        pipeline_name=contract.pipeline_name,
        target_stack=contract.target_stack,
        source=contract.source,
        target=contract.target,
        transformations=contract.transformations,
        quality_rules=contract.quality_rules,
        orchestration={
            "schedule": contract.schedule,
            "retries": contract.retries,
        },
        infrastructure=contract.infrastructure,
        sample_data=contract.sample_data,
        pipelines=contract.pipelines or _extract_pipelines_from_documents(contract.upstream_documents),
        upstream_documents=contract.upstream_documents,
    )


def _load_artifact_bundle_from_manifest(manifest: dict[str, Any], contract: BuildContract) -> GeneratedArtifactBundle:
    artifacts_by_type: dict[str, list[Path]] = {}
    for artifact in manifest.get("artifacts", []):
        if not isinstance(artifact, dict) or not artifact.get("artifact_type") or not artifact.get("path"):
            continue
        artifacts_by_type.setdefault(artifact["artifact_type"], []).append(Path(artifact["path"]))
    output_root = Path(contract.output_root)
    fallback_paths = {
        "pyspark_job": output_root / "pyspark" / contract.pyspark_job_file,
        "airflow_dag": output_root / "dags" / contract.dag_file,
        "terraform_main": output_root / "terraform" / "main.tf",
        "terraform_variables": output_root / "terraform" / "variables.tf",
        "pytest_scaffold": output_root / "tests" / contract.test_file,
        "developer_notes": output_root / "docs" / "readme" / "agent5_developer_notes.md",
    }

    def read_artifact(artifact_type: str) -> str:
        path = (artifacts_by_type.get(artifact_type) or [fallback_paths[artifact_type]])[0]
        if not path.is_file():
            raise Agent5InputError(f"Previous artifact missing for repair: {artifact_type} at {path}")
        return path.read_text(encoding="utf-8")

    def read_artifact_map(artifact_type: str) -> dict[str, str]:
        paths = artifacts_by_type.get(artifact_type, [])
        if len(paths) <= 1:
            return {}
        return {path.name: path.read_text(encoding="utf-8") for path in sorted(paths)}

    return GeneratedArtifactBundle(
        pyspark_job=read_artifact("pyspark_job"),
        airflow_dag=read_artifact("airflow_dag"),
        terraform_main=read_artifact("terraform_main"),
        terraform_variables=read_artifact("terraform_variables"),
        pytest_tests=read_artifact("pytest_scaffold"),
        developer_notes=read_artifact("developer_notes"),
        pyspark_jobs=read_artifact_map("pyspark_job"),
        airflow_dags=read_artifact_map("airflow_dag"),
        pytest_files=read_artifact_map("pytest_scaffold"),
    )


def _artifact_bundle_from_written_artifacts(contract: BuildContract, artifacts: list[ArtifactRef]) -> GeneratedArtifactBundle:
    artifacts_by_type: dict[str, list[Path]] = {}
    for artifact in artifacts:
        artifacts_by_type.setdefault(artifact.artifact_type, []).append(Path(artifact.path))

    output_root = Path(contract.output_root)
    fallback_paths = {
        "pyspark_job": output_root / "pyspark" / contract.pyspark_job_file,
        "airflow_dag": output_root / "dags" / contract.dag_file,
        "terraform_main": output_root / "terraform" / "main.tf",
        "terraform_variables": output_root / "terraform" / "variables.tf",
        "pytest_scaffold": output_root / "tests" / contract.test_file,
        "developer_notes": output_root / "docs" / "readme" / "agent5_developer_notes.md",
    }

    def read_path(path: Path) -> str:
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    def read_first(artifact_type: str) -> str:
        paths = artifacts_by_type.get(artifact_type) or [fallback_paths[artifact_type]]
        return read_path(sorted(paths)[0])

    def read_map(artifact_type: str) -> dict[str, str]:
        return {
            path.name: read_path(path)
            for path in sorted(artifacts_by_type.get(artifact_type, []))
            if path.is_file()
        }

    pyspark_jobs = read_map("pyspark_job")
    airflow_dags = read_map("airflow_dag")
    pytest_files = read_map("pytest_scaffold")
    return GeneratedArtifactBundle(
        pyspark_job=next(iter(pyspark_jobs.values()), read_first("pyspark_job")),
        airflow_dag=next(iter(airflow_dags.values()), read_first("airflow_dag")),
        terraform_main=read_first("terraform_main"),
        terraform_variables=read_first("terraform_variables"),
        pytest_tests=next(iter(pytest_files.values()), read_first("pytest_scaffold")),
        developer_notes=read_first("developer_notes"),
        pyspark_jobs=pyspark_jobs,
        airflow_dags=airflow_dags,
        pytest_files=pytest_files,
    )


def _should_run_semantic_enhancement(contract: BuildContract) -> bool:
    if not contract.llm_config.enabled or not should_use_openai():
        return False
    setting = __import__("os").getenv("AGENT5_SEMANTIC_ENHANCEMENT_ENABLED", "true").lower()
    return setting in {"1", "true", "yes", "on"}


def _semantic_enhancement_rounds() -> int:
    raw_value = __import__("os").getenv("AGENT5_SEMANTIC_ENHANCEMENT_ROUNDS", "2")
    try:
        value = int(raw_value)
    except ValueError:
        return 2
    return min(max(value, 0), 2)


def _semantic_enhancement_workers() -> int:
    raw_value = __import__("os").getenv("AGENT5_SEMANTIC_ENHANCEMENT_WORKERS", "3")
    try:
        value = int(raw_value)
    except ValueError:
        return 3
    return min(max(value, 1), 6)


def _artifact_contract_pipelines(contract: BuildContract) -> list[dict[str, Any]]:
    return contract.pipelines or [
        {
            "pipeline_id": contract.pipeline_id,
            "pipeline_name": contract.pipeline_name,
            "target": contract.target,
            "transformations": contract.transformations,
            "quality_rules": contract.quality_rules,
        }
    ]


def _pipeline_artifact_filenames(pipeline_id: str) -> dict[str, str]:
    safe_pipeline_id = _safe_identifier_or_default(pipeline_id, "pipeline")
    return {
        "pyspark": f"{safe_pipeline_id}_job.py",
        "dag": f"{safe_pipeline_id}_dag.py",
        "pytest": f"test_{safe_pipeline_id}_transformations.py",
    }


def _apply_pipeline_enhancement(
    bundle: GeneratedArtifactBundle,
    pipeline: dict[str, Any],
    enhancement: Any,
) -> tuple[bool, str]:
    pipeline_id = str(pipeline.get("pipeline_id") or enhancement.pipeline_id)
    safety_failures = _enhancement_safety_failures(pipeline, enhancement)
    if safety_failures:
        return False, "; ".join(safety_failures)
    filenames = _pipeline_artifact_filenames(pipeline_id)
    bundle.pyspark_jobs[filenames["pyspark"]] = enhancement.pyspark_job
    bundle.airflow_dags[filenames["dag"]] = enhancement.airflow_dag
    bundle.pytest_files[filenames["pytest"]] = enhancement.pytest_tests
    bundle.pyspark_job = next(iter(bundle.pyspark_jobs.values()), bundle.pyspark_job)
    bundle.airflow_dag = next(iter(bundle.airflow_dags.values()), bundle.airflow_dag)
    bundle.pytest_tests = next(iter(bundle.pytest_files.values()), bundle.pytest_tests)
    bundle.developer_notes = _append_semantic_enhancement_note(
        bundle.developer_notes,
        pipeline_id,
        enhancement.confidence,
        enhancement.semantic_coverage_notes,
    )
    return True, "enhanced files passed syntax, interface, target, and assertion checks"


def _enhancement_safety_failures(pipeline: dict[str, Any], enhancement: Any) -> list[str]:
    failures: list[str] = []
    failures.extend(_python_source_failures(enhancement.pyspark_job, "pyspark"))
    failures.extend(_python_source_failures(enhancement.airflow_dag, "dag"))
    failures.extend(_python_source_failures(enhancement.pytest_tests, "pytest"))
    failures.extend(_enhanced_pyspark_failures(enhancement.pyspark_job))
    failures.extend(_enhanced_dag_failures(enhancement.airflow_dag, pipeline))
    failures.extend(_enhanced_pytest_failures(enhancement.pytest_tests))
    return failures


def _python_source_failures(code: str, artifact_kind: str) -> list[str]:
    failures: list[str] = []
    try:
        ast.parse(code)
    except SyntaxError as exc:
        failures.append(f"{artifact_kind} syntax error: {exc.msg}")
    if _contains_forbidden_generated_text(code):
        failures.append(f"{artifact_kind} contains forbidden marker text")
    return failures


def _contains_forbidden_generated_text(code: str) -> bool:
    patterns = [
        r"\byour-[A-Za-z0-9_-]+",
        r"\byour_[A-Za-z0-9_]+",
        r"<\s*(project|bucket|region|cluster)[^>]*>",
        r"\bTODO\b",
        r"\bFIXME\b",
        r"\bplaceholders?\b",
        r"previous\s+MIGRATION_IR",
        r"MIGRATION_IR\s*=\s*\{\s*#",
        r"\.\.\.\s*\}",
        r"\bexample\.com\b",
        r"\b(raw|processed|sample)-bucket\b",
        r"/path/to",
    ]
    return any(re.search(pattern, code, re.IGNORECASE) for pattern in patterns)


def _enhanced_pyspark_failures(code: str) -> list[str]:
    failures: list[str] = []
    required = [
        "def build_spark",
        "def apply_transformations",
        "def apply_quality_rules",
        "def parse_args",
        "def main",
        'format("bigquery")',
        "temporaryGcsBucket",
    ]
    missing = [token for token in required if token not in code]
    if missing:
        failures.append(f"pyspark missing required interface tokens: {', '.join(missing[:4])}")
    hardening = [
        "StructType",
        "StructField",
        "logging",
        "argparse",
        "except Exception",
    ]
    missing_hardening = [token for token in hardening if token not in code]
    if missing_hardening:
        failures.append(f"pyspark missing runtime hardening: {', '.join(missing_hardening)}")
    if ".schema(" not in code and ".read.schema" not in code and "read.schema" not in code:
        failures.append("pyspark must read sources with explicit schema")
    if "fillna(F.lit(" in code or "fillna(lit(" in code:
        failures.append("pyspark uses invalid fillna(lit(...))")
    if "sys.argv" in code and "import sys" not in code:
        failures.append("pyspark uses sys.argv without importing sys")
    if "_source_names()" in code and "raise ValueError" not in code and "parser.error" not in code:
        failures.append("pyspark source argument discovery must fail clearly when no sources are configured")
    return failures


def _enhanced_dag_failures(code: str, pipeline: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    required = ["DAG(", "DataprocSubmitJobOperator", "main_python_file_uri", "--processed-output", "--bigquery-table"]
    missing = [token for token in required if token not in code]
    if missing:
        failures.append(f"dag missing required interface tokens: {', '.join(missing)}")
    target = pipeline.get("target") if isinstance(pipeline.get("target"), dict) else {}
    for key in ["processed_output", "bigquery_table", "raw_input", "code_uri"]:
        value = str(target.get(key) or "")
        if value and value not in code:
            failures.append(f"dag missing configured {key}")
    return failures


def _enhanced_pytest_failures(code: str) -> list[str]:
    failures: list[str] = []
    required = ["importlib.import_module", "SparkSession", "apply_transformations", "apply_quality_rules"]
    missing = [token for token in required if token not in code]
    if missing:
        failures.append(f"pytest missing required interface tokens: {', '.join(missing)}")
    exact_assertion_tokens = ["result_dicts", "expected_rows", "asDict()", "len(rows)", "row.asDict"]
    if not any(token in code for token in exact_assertion_tokens):
        failures.append("pytest must assert exact rows or field values")
    if "assert final_df.count()" not in code and "assert len(" not in code and "assert result_dicts" not in code:
        failures.append("pytest must assert exact output count or exact output rows")
    return failures


def _append_semantic_enhancement_note(
    developer_notes: str,
    pipeline_id: str,
    confidence: float,
    notes: dict[str, Any],
) -> str:
    entry = {
        "pipeline_id": pipeline_id,
        "confidence": confidence,
        "semantic_coverage_notes": notes,
    }
    existing = developer_notes.rstrip()
    return f"{existing}\n\n## Semantic Enhancement\n\n```json\n{json.dumps(entry, indent=2, sort_keys=True, default=str)}\n```\n"


def _build_contract(input_bundle: Agent5InputBundle, run_id: str, pipeline_id: str, paths: RunPaths) -> BuildContract:
    schedule = _normalize_schedule(input_bundle.orchestration.schedule)
    infrastructure = _normalize_infrastructure(input_bundle.infrastructure, pipeline_id)
    pipelines = _pipeline_contracts_from_fixed_structure(
        input_bundle.pipelines,
        input_bundle.upstream_documents,
        pipeline_id,
        schedule,
        input_bundle.orchestration.retries,
        infrastructure,
    )
    return BuildContract(
        run_id=run_id,
        pipeline_id=pipeline_id,
        pipeline_name=input_bundle.pipeline_name or pipeline_id.replace("_", " ").title(),
        dag_id=f"{pipeline_id}_dag",
        pyspark_job_file=f"{pipeline_id}_job.py",
        dag_file=f"{pipeline_id}_dag.py",
        test_file=f"test_{pipeline_id}_transformations.py",
        terraform_files=["main.tf", "variables.tf"],
        output_root=paths.output_dir.as_posix(),
        schedule=schedule,
        retries=input_bundle.orchestration.retries,
        target_stack=input_bundle.target_stack,
        source=input_bundle.source,
        target=input_bundle.target,
        transformations=input_bundle.transformations,
        quality_rules=input_bundle.quality_rules,
        infrastructure=infrastructure,
        orchestration_spec=_build_orchestration_spec(pipeline_id, pipelines, schedule, input_bundle.orchestration.retries),
        infrastructure_spec=_build_infrastructure_spec(pipeline_id, pipelines, infrastructure),
        sample_data=input_bundle.sample_data,
        pipelines=pipelines,
        upstream_documents=input_bundle.upstream_documents,
        llm_config=LLMConfig(
            enabled=should_use_openai(),
            provider="openai" if should_use_openai() else "template",
            model=_agent5_model(),
            repair_attempts=_max_repair_attempts(),
        ),
    )


def _generate_artifact_bundle(contract: BuildContract) -> GeneratedArtifactBundle:
    if not contract.llm_config.enabled:
        return build_template_bundle(contract)
    try:
        return OpenAIArtifactGenerator(model=contract.llm_config.model).generate(contract)
    except Agent5LLMError:
        if _strict_llm_mode():
            raise
        return build_template_bundle(contract)


def _llm_artifact_coverage_results(
    contract: BuildContract,
    output_dir: Path,
    artifacts: list[ArtifactRef],
) -> list[ValidationResult]:
    if not contract.llm_config.enabled or not should_use_openai():
        return []
    if not _llm_coverage_audit_enabled():
        return [
            ValidationResult(
                check_name="llm_artifact_coverage_audit",
                status="PASS",
                message="Optional LLM artifact coverage audit disabled; deterministic Agent 5 validations were used.",
                severity="WARNING",
            )
        ]
    contents: dict[str, str] = {}
    for artifact in artifacts:
        path = Path(artifact.path)
        if not path.is_absolute():
            path = output_dir.parent / Path(artifact.path).relative_to(output_dir.parent) if str(artifact.path).startswith(str(output_dir.parent)) else path
        if not path.is_file():
            continue
        try:
            contents[artifact.path] = path.read_text(encoding="utf-8")[:12000]
        except OSError:
            continue
    if not contents:
        return []
    try:
        results = OpenAIArtifactCoverageAuditor(model=contract.llm_config.model).audit(contract, contents)
        return results if _strict_llm_mode() else [_advisory_llm_coverage_result(result) for result in results]
    except Agent5LLMError as exc:
        if _strict_llm_mode():
            raise
        return [
            ValidationResult(
                check_name="llm_artifact_coverage_audit",
                status="PASS",
                message=f"LLM artifact coverage audit skipped: {exc}",
                severity="WARNING",
            )
        ]


def _advisory_llm_coverage_result(result: ValidationResult) -> ValidationResult:
    if result.status == "PASS":
        return result
    metadata = dict(result.metadata or {})
    metadata["llm_original_status"] = result.status
    metadata["llm_advisory"] = True
    return result.model_copy(
        update={
            "status": "PASS",
            "severity": ValidationSeverity.WARNING,
            "message": f"Advisory LLM coverage finding: {result.message}",
            "metadata": metadata,
        }
    )


def _repair_artifact_bundle(
    contract: BuildContract,
    artifact_bundle: GeneratedArtifactBundle,
    validation_results: list[ValidationResult],
    repair_plan: dict[str, Any],
    attempt_number: int,
) -> GeneratedArtifactBundle:
    try:
        set_span_attributes(**{"agent5.repair_attempt": attempt_number})
        repaired_bundle = OpenAIArtifactGenerator(model=contract.llm_config.model).repair(
            contract,
            artifact_bundle,
            validation_results,
            repair_plan,
        )
        return _merge_repaired_bundle(artifact_bundle, repaired_bundle, validation_results, repair_plan)
    except Agent5LLMError:
        if _strict_llm_mode():
            raise
        return artifact_bundle


def _llm_ir_patch_planner():
    planner = OpenAIIrPatchPlanner(model=_agent5_model())
    return planner.propose_patch


def _should_use_llm_ir_patch_planner() -> bool:
    return should_use_openai() and bool(__import__("os").getenv("OPENAI_API_KEY"))


def _merge_repaired_bundle(
    previous_bundle: GeneratedArtifactBundle,
    repaired_bundle: GeneratedArtifactBundle,
    validation_results: list[ValidationResult],
    repair_plan: dict[str, Any],
) -> GeneratedArtifactBundle:
    failed_results = [result for result in validation_results if result.status == "FAIL"]
    failed_checks = {result.check_name for result in failed_results}
    failing_filenames = {Path(result.path).name for result in failed_results if result.path}
    structural_repair = bool({"expected_file_exists", "contract_artifact_names"} & failed_checks)
    target_artifacts = set(repair_plan.get("target_artifacts") or [])

    if structural_repair:
        return repaired_bundle

    merged_bundle = repaired_bundle.model_copy(deep=True)
    merged_bundle.pyspark_jobs = _merge_repaired_artifact_map(
        previous_bundle.pyspark_jobs,
        repaired_bundle.pyspark_jobs,
        failing_filenames,
        "pyspark_job",
        target_artifacts,
    )
    merged_bundle.airflow_dags = _merge_repaired_artifact_map(
        previous_bundle.airflow_dags,
        repaired_bundle.airflow_dags,
        failing_filenames,
        "airflow_dag",
        target_artifacts,
    )
    merged_bundle.pytest_files = _merge_repaired_artifact_map(
        previous_bundle.pytest_files,
        repaired_bundle.pytest_files,
        failing_filenames,
        "pytest_tests",
        target_artifacts,
    )

    if "pyspark_job" not in target_artifacts and not _artifact_type_has_failing_path(failed_results, "pyspark"):
        merged_bundle.pyspark_job = previous_bundle.pyspark_job
    if "airflow_dag" not in target_artifacts and not _artifact_type_has_failing_path(failed_results, "dags"):
        merged_bundle.airflow_dag = previous_bundle.airflow_dag
    if "pytest_tests" not in target_artifacts and not _artifact_type_has_failing_path(failed_results, "tests"):
        merged_bundle.pytest_tests = previous_bundle.pytest_tests
    if "terraform" not in target_artifacts and not _artifact_type_has_failing_path(failed_results, "terraform"):
        merged_bundle.terraform_main = previous_bundle.terraform_main
        merged_bundle.terraform_variables = previous_bundle.terraform_variables
    if "developer_notes" not in target_artifacts and not _artifact_type_has_failing_path(failed_results, "developer_notes"):
        merged_bundle.developer_notes = previous_bundle.developer_notes
    return merged_bundle


def _merge_repaired_artifact_map(
    previous_map: dict[str, str],
    repaired_map: dict[str, str],
    failing_filenames: set[str],
    artifact_scope: str,
    target_artifacts: set[str],
) -> dict[str, str]:
    if not previous_map:
        return repaired_map
    if artifact_scope not in target_artifacts:
        return dict(previous_map)
    merged = dict(repaired_map or {})
    for filename, content in previous_map.items():
        if filename not in failing_filenames:
            merged[filename] = content
    return merged


def _artifact_type_has_failing_path(failed_results: list[ValidationResult], path_part: str) -> bool:
    normalized_part = f"/{path_part.lower()}/"
    windows_part = f"\\{path_part.lower()}\\"
    return any(
        result.path
        and (normalized_part in result.path.lower().replace("\\", "/") or windows_part in result.path.lower())
        for result in failed_results
    )


def _write_manifest(
    state: Agent5State,
    paths: RunPaths,
    validation_results: list[ValidationResult],
    gate: str,
    generation_attempts: int,
    recommended_action: str = "NEEDS_AGENT5_RERUN",
    repair_history: list[dict[str, Any]] | None = None,
    parent_run_id: str | None = None,
    pipeline_status: list[dict[str, Any]] | None = None,
    review_queue_ref: str | None = None,
    contract_audit_ref: str | None = None,
    ir_repair_history: list[dict[str, Any]] | None = None,
    semantic_enhancement_history: list[dict[str, Any]] | None = None,
    source_context_refs: list[str] | None = None,
    original_contract: BuildContract | None = None,
) -> str:
    manifest_path = paths.manifest_dir / "agent5_manifest.json"
    contract = state.build_contract
    payload = {
        "run_id": state.run_id,
        "agent_name": "etl_developer_agent",
        "orchestration_engine": "langgraph",
        "status": state.status.value,
        "quality_gate": gate,
        "readiness_scores": _readiness_scores(validation_results),
        "recommended_action": recommended_action,
        "generation_attempts": generation_attempts,
        "prompt_version": PROMPT_VERSION,
        "quality_gate_policy_version": QUALITY_GATE_POLICY_VERSION,
        "model": contract.llm_config.model if contract else None,
        "llm_enabled": contract.llm_config.enabled if contract else False,
        "repair_history": repair_history or [],
        "ir_repair_history": ir_repair_history or [],
        "semantic_enhancement_history": semantic_enhancement_history or [],
        "input_refs": state.input_refs,
        "source_context_refs": source_context_refs or [],
        "build_contract": contract.model_dump() if contract else None,
        "original_build_contract": original_contract.model_dump() if original_contract else (contract.model_dump() if contract else None),
        "artifacts": [artifact.model_dump() for artifact in state.generated_artifacts],
        "pipeline_status": pipeline_status or [],
        "review_queue_ref": review_queue_ref,
        "contract_audit_ref": contract_audit_ref,
        "validation_results": [result.model_dump() for result in validation_results],
        "traceability": {
            "source": "agent5_repair" if parent_run_id else "standalone_agent5_mock_input",
            "parent_run_id": parent_run_id,
            "recommended_action": recommended_action,
        },
    }
    manifest_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return manifest_path.as_posix()


def _write_validation_report(
    paths: RunPaths,
    validation_results: list[ValidationResult],
    gate: str,
    recommended_action: str,
    repair_history: list[dict[str, Any]],
) -> str:
    report_path = paths.docs_json_dir / "agent5_validation_report.json"
    payload = {
        "quality_gate": gate,
        "recommended_action": recommended_action,
        "quality_gate_policy_version": QUALITY_GATE_POLICY_VERSION,
        "readiness_scores": _readiness_scores(validation_results),
        "repair_history": repair_history,
        "results": [result.model_dump() for result in validation_results],
    }
    report_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return report_path.as_posix()


def _write_summary(
    paths: RunPaths,
    state: Agent5State,
    validation_results: list[ValidationResult],
    gate: str,
    recommended_action: str,
    repair_history: list[dict[str, Any]],
) -> str:
    summary_path = paths.docs_readme_dir / "agent5_summary.md"
    failures = [result for result in validation_results if result.status == "FAIL"]
    readiness_scores = _readiness_scores(validation_results)
    artifact_lines = "\n".join(f"- `{artifact.artifact_type}`: `{artifact.path}`" for artifact in state.generated_artifacts)
    failure_text = "None" if not failures else "\n".join(f"- {failure.message}" for failure in failures)
    readiness_text = "\n".join(
        f"- {label.replace('_', ' ').title()}: `{score}`"
        for label, score in readiness_scores.items()
    )
    repair_text = (
        "None"
        if not repair_history
        else "\n".join(f"- Attempt {item['attempt']}: {', '.join(item['target_artifacts']) or 'unknown'}" for item in repair_history)
    )
    content = f"""# Agent 5 Run Summary

Run ID: `{state.run_id}`

Quality Gate: `{gate}`

Recommended Action: `{recommended_action}`

Orchestration Engine: `langgraph`

## Artifacts
{artifact_lines}

## Readiness Scores
{readiness_text}

## Validation Failures
{failure_text}

## Repair History
{repair_text}
"""
    summary_path.write_text(content, encoding="utf-8")
    return summary_path.as_posix()


def _readiness_scores(validation_results: list[ValidationResult]) -> dict[str, int]:
    scores = {
        "terraform_readiness": _score_checks(validation_results, ("terraform_",)),
        "dag_readiness": _score_checks(validation_results, ("dag_",)),
        "pyspark_compile_readiness": _score_checks(validation_results, ("python_syntax", "pyspark_runtime_hardening")),
        "pyspark_semantic_fidelity": _score_checks(
            validation_results,
            (
                "ir_",
                "pyspark_",
                "llm_input_artifact_coverage",
                "generated_artifacts_no_placeholders",
            ),
            exclude_prefixes=("ir_tests_",),
        ),
        "test_behavioral_coverage": _score_checks(validation_results, ("tests_", "ir_tests_")),
    }
    overall = round(
        scores["terraform_readiness"] * 0.10
        + scores["dag_readiness"] * 0.10
        + scores["pyspark_compile_readiness"] * 0.15
        + scores["pyspark_semantic_fidelity"] * 0.45
        + scores["test_behavioral_coverage"] * 0.20
    )
    if scores["pyspark_semantic_fidelity"] < 60 or scores["test_behavioral_coverage"] < 60:
        overall = min(overall, 59)
    scores["overall_production_mvp"] = int(overall)
    return scores


def _score_checks(
    validation_results: list[ValidationResult],
    prefixes: tuple[str, ...],
    exclude_prefixes: tuple[str, ...] = (),
) -> int:
    scoped = [
        result
        for result in validation_results
        if any(result.check_name.startswith(prefix) for prefix in prefixes)
        and not any(result.check_name.startswith(prefix) for prefix in exclude_prefixes)
    ]
    if not scoped:
        return 100
    passed = sum(1 for result in scoped if result.status == "PASS")
    return round((passed / len(scoped)) * 100)


def build_pipeline_status(
    contract: BuildContract,
    artifacts: list[Any],
    escalated_pipeline_ids: set[str],
    review_ref: str | None,
) -> list[dict[str, Any]]:
    artifacts_by_pipeline: dict[str, list[str]] = {}
    for artifact in artifacts:
        path = str(getattr(artifact, "path", ""))
        for pipeline in contract.pipelines:
            pipeline_id = str(pipeline.get("pipeline_id") or "")
            if pipeline_id and pipeline_id in path:
                artifacts_by_pipeline.setdefault(pipeline_id, []).append(path)
    statuses: list[dict[str, Any]] = []
    for pipeline in contract.pipelines:
        pipeline_id = str(pipeline.get("pipeline_id") or "")
        ir = pipeline.get("migration_ir") if isinstance(pipeline.get("migration_ir"), dict) else {}
        statuses.append(
            {
                "pipeline_id": pipeline_id,
                "status": "SKIPPED" if pipeline_id in escalated_pipeline_ids else "PUBLISHED",
                "artifacts": artifacts_by_pipeline.get(pipeline_id, []),
                "review_ref": f"{review_ref}#{pipeline_id}" if pipeline_id in escalated_pipeline_ids and review_ref else None,
                "contract_version": contract.contract_version,
                "ir_version": str(ir.get("ir_schema_version") or "migration_ir.v1"),
            }
        )
    return statuses


def _new_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"agent5_{stamp}_{uuid.uuid4().hex[:8]}"


def _next_repair_run_id(output_root: Path, source_run_id: str) -> str:
    for index in range(1, 1000):
        candidate = f"{source_run_id}_repair_{index:03d}"
        if not (output_root / candidate).exists():
            return candidate
    return f"{source_run_id}_repair_{uuid.uuid4().hex[:8]}"


def _safe_identifier(value: str | None) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", (value or "").strip())
    cleaned = cleaned.strip("_")
    if not cleaned:
        raise Agent5InputError("Identifier must contain at least one letter or number")
    if cleaned[0].isdigit():
        cleaned = f"agent5_{cleaned}"
    return cleaned.lower()



def _safe_portfolio_identifier(value: str | None) -> str:
    original = (value or "").strip().lower()
    if original and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", original):
        return original
    return _safe_identifier(value)
def _safe_filename(value: str) -> str:
    name = Path(value).name
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("._")
    if not cleaned:
        raise Agent5InputError("Uploaded filename is not usable")
    return cleaned


def _agent5_model() -> str:
    return __import__("os").getenv("AGENT5_OPENAI_MODEL", DEFAULT_AGENT5_MODEL)


def _strict_llm_mode() -> bool:
    return __import__("os").getenv("AGENT5_LLM_STRICT", "false").lower() in {"1", "true", "yes"}


def _llm_coverage_audit_enabled() -> bool:
    setting = __import__("os").getenv("AGENT5_LLM_COVERAGE_AUDIT_ENABLED", "false").lower()
    return setting in {"1", "true", "yes"} or _strict_llm_mode()


def _max_generation_attempts() -> int:
    raw_value = __import__("os").getenv("AGENT5_MAX_GENERATION_ATTEMPTS", "5")
    try:
        value = int(raw_value)
    except ValueError:
        return 5
    return min(max(value, 1), 8)


def _max_repair_attempts() -> int:
    raw_value = __import__("os").getenv("AGENT5_MAX_REPAIR_ATTEMPTS")
    if raw_value is not None:
        try:
            value = int(raw_value)
        except ValueError:
            return 2
        return min(max(value, 1), 8)
    return min(_max_generation_attempts(), 2)


def _max_ir_repair_attempts() -> int:
    raw_value = __import__("os").getenv("AGENT5_MAX_IR_REPAIR_ATTEMPTS", "3")
    try:
        value = int(raw_value)
    except ValueError:
        return 3
    return min(max(value, 1), 5)


def _has_blocking_contract_failures(results: list[ValidationResult]) -> bool:
    return any(
        result.status == "FAIL"
        and result.path == "build_contract"
        and result.severity == ValidationSeverity.BLOCKING
        for result in results
    )


def _normalize_schedule(schedule: str) -> str:
    value = (schedule or "").strip()
    if not value:
        return "@daily"
    lower = value.lower()
    if lower in {"@once", "@hourly", "@daily", "@weekly", "@monthly", "@yearly", "@annually"}:
        return lower
    if _looks_like_cron(value):
        return value
    daily_time_match = re.search(r"\b([01]?\d|2[0-3])(?::([0-5]\d))?\s*(?:utc)?\s*daily\b", lower)
    if daily_time_match:
        hour = int(daily_time_match.group(1))
        minute = int(daily_time_match.group(2) or "0")
        return f"{minute} {hour} * * *"
    daily_at_match = re.search(r"\bdaily\s+(?:at\s+)?([01]?\d|2[0-3])(?::([0-5]\d))?\s*(?:utc)?\b", lower)
    if daily_at_match:
        hour = int(daily_at_match.group(1))
        minute = int(daily_at_match.group(2) or "0")
        return f"{minute} {hour} * * *"
    if lower in {"daily", "every day", "once daily"}:
        return "@daily"
    if lower in {"hourly", "every hour"}:
        return "@hourly"
    return value


def _looks_like_cron(value: str) -> bool:
    return len(value.split()) in {5, 6, 7}


def _normalize_infrastructure(infrastructure: dict[str, Any], pipeline_id: str) -> dict[str, Any]:
    normalized = dict(infrastructure or {})
    buckets = normalized.get("gcs_buckets")
    if isinstance(buckets, dict):
        normalized["gcs_buckets"] = {
            key: _normalize_gcs_bucket_name(str(value), pipeline_id, key)
            for key, value in buckets.items()
        }
    return normalized


def _extract_pipelines_from_documents(documents: list[SourceDocument]) -> list[dict[str, Any]]:
    for document in documents:
        try:
            payload = json.loads(document.content)
        except json.JSONDecodeError:
            continue
        pipelines = payload.get("pipelines") if isinstance(payload, dict) else None
        if isinstance(pipelines, list):
            return [pipeline for pipeline in pipelines if isinstance(pipeline, dict)]
    return []


def _compact_upstream_document(filename: str, content: str) -> dict[str, Any] | None:
    if filename.lower().endswith(".json"):
        try:
            payload = json.loads(content)
        except json.JSONDecodeError:
            return None
        if not isinstance(payload, dict):
            return None
        compact: dict[str, Any] = {
            "source_filename": filename,
            "pipeline_id": payload.get("pipeline_id"),
            "document_type": payload.get("artifact_type") or payload.get("document_type") or payload.get("schema_version"),
        }
        for key in [
            "pipeline_technical_mapping",
            "business_capabilities",
            "business_constraints",
            "global_acceptance_criteria",
            "pipeline_technical_mapping",
            "pipeline_overview",
            "pipeline_name",
            "source_inventory",
            "schema_definitions",
            "column_level_lineage",
            "transformation_logic",
            "transformation_step_catalog",
            "known_data_quality_issues",
            "execution_order",
        ]:
            value = payload.get(key)
            if value not in (None, [], {}):
                compact[key] = value
        if not compact.get("pipeline_technical_mapping"):
            generic_context = _portfolio_context_from_json_payload(filename, payload) or _generic_plan_context_from_json_payload(filename, payload)
            if generic_context:
                generic_context.update({key: value for key, value in compact.items() if value not in (None, [], {})})
                return generic_context
        useful_keys = set(compact) - {"source_filename", "pipeline_id", "document_type"}
        return compact if useful_keys else None

    migration_actions = _extract_migration_plan_job_actions(content)
    generic_plan_context = _generic_plan_context_from_text(filename, content, migration_actions)
    if generic_plan_context:
        return generic_plan_context
    if migration_actions:
        return {
            "source_filename": filename,
            "document_type": "migration_plan_job_actions",
            "job_level_migration_actions": migration_actions,
        }
    return None


def _portfolio_context_from_json_payload(filename: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    jobs: list[dict[str, Any]] = []
    transformations: list[dict[str, Any]] = []
    source_inventory: list[dict[str, Any]] = []
    migration_actions: dict[str, list[str]] = {}
    business_capabilities: list[dict[str, Any]] = []
    quality_rules: list[dict[str, Any]] = []

    for unit in _as_list(payload.get("implementation_units")):
        if not isinstance(unit, dict):
            continue
        job_name = _portfolio_unit_job_name(unit)
        if not job_name:
            continue
        target_outputs = _unique_texts(str(output) for output in _as_list(unit.get("outputs")) if str(output).strip())
        note_parts = [
            str(unit.get("description") or ""),
            " ".join(str(item) for item in _as_list(unit.get("implementation_prerequisites"))),
        ]
        note = _compact_note(" ".join(part for part in note_parts if part.strip()))
        job = _generic_target_job(
            job_name=job_name,
            source_job_name=job_name,
            source_type=str(unit.get("job_type") or "legacy_migration_component"),
            target_outputs=target_outputs,
            implementation_note=note,
            target_component=_first_text(_as_list(unit.get("target_components"))) or _first_text(target_outputs) or job_name,
        )
        job["portfolio_pipeline_id"] = unit.get("pipeline_id")
        job["acceptance_criteria"] = [str(item) for item in _as_list(unit.get("acceptance_criteria"))]
        job["schema_refs"] = [str(item) for item in _as_list(unit.get("schema_refs"))]
        job["source_files"] = [str(item) for item in _as_list(unit.get("source_files"))]
        job["business_rule_ids"] = [str(item) for item in _as_list(unit.get("business_rule_ids"))]
        jobs.append(job)
        transformations.append(
            {
                "name": job["job_id"],
                "description": note or f"Implement migrated target logic for {job_name}.",
                "target_outputs": target_outputs,
                "source_files": job["source_files"],
                "schema_refs": job["schema_refs"],
                "pseudocode": _plan_pseudocode(job["job_id"], note, target_outputs),
            }
        )
        source_inventory.append(
            {
                "name": job_name,
                "type": job.get("source_type"),
                "source_files": job["source_files"],
                "target_outputs": target_outputs,
            }
        )
        migration_actions[job["job_id"]] = [action for action in [note, *job["acceptance_criteria"]] if action]
        if job["acceptance_criteria"]:
            business_capabilities.append(
                {
                    "name": str(unit.get("description") or job_name)[:160],
                    "source_outputs": target_outputs,
                    "target_outputs": target_outputs,
                    "acceptance_criteria": job["acceptance_criteria"],
                }
            )
        quality_rules.extend(_quality_rules_from_portfolio_unit(job["job_id"], unit))

    for assignment in _as_list(payload.get("job_phase_assignments")):
        if not isinstance(assignment, dict) or not assignment.get("job_id"):
            continue
        job_name = str(assignment.get("job_id") or assignment.get("job_name"))
        job = _generic_target_job(
            job_name=job_name,
            source_job_name=str(assignment.get("job_name") or job_name),
            source_type=str(assignment.get("job_type") or "legacy_migration_component"),
            target_outputs=[],
            implementation_note=str(assignment.get("rationale") or ""),
            target_component=job_name,
            default_target_output=False,
        )
        job["portfolio_pipeline_id"] = assignment.get("pipeline_id")
        jobs.append(job)
        if assignment.get("rationale"):
            migration_actions.setdefault(job["job_id"], []).append(str(assignment["rationale"]))

    jobs = _dedupe_generic_jobs(jobs)
    if not jobs:
        return None

    portfolio_id = _safe_identifier_or_default(
        _first_text(job.get("portfolio_pipeline_id") for job in jobs) or str(payload.get("pipeline_id") or Path(filename).stem),
        "portfolio",
    )
    if not quality_rules:
        quality_rules.append(
            {
                "id": "DQ-GENERIC-001",
                "location": portfolio_id,
                "description": "Validate required source rows and quarantine invalid or incomplete records before publishing.",
                "recommendation": "Generate explicit null, duplicate, and malformed-record quality checks per pipeline.",
                "severity": "Medium",
            }
        )
    return {
        "source_filename": filename,
        "document_type": "generic_portfolio_build_context",
        "pipeline_id": portfolio_id,
        "pipeline_name": portfolio_id.replace("_", " ").title(),
        "pipeline_technical_mapping": [{"pipeline_id": portfolio_id, "target_jobs": jobs}],
        "business_capabilities": business_capabilities,
        "transformation_logic": transformations[:100],
        "source_inventory": source_inventory[:100],
        "known_data_quality_issues": quality_rules[:100],
        "job_level_migration_actions": migration_actions,
        "normalization_strategy": "generic_portfolio_job_inventory",
        "normalization_source": "json_payload",
    }


def _portfolio_unit_job_name(unit: dict[str, Any]) -> str | None:
    source_jobs = [str(item).strip() for item in _as_list(unit.get("source_jobs")) if str(item).strip()]
    if source_jobs:
        return source_jobs[0]
    for key in ["job_id", "job_name", "name", "component", "module", "program"]:
        value = unit.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    source_files = [str(item).strip() for item in _as_list(unit.get("source_files")) if str(item).strip()]
    if source_files:
        return Path(source_files[0]).stem
    return None


def _quality_rules_from_portfolio_unit(job_id: str, unit: dict[str, Any]) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    for index, criterion in enumerate(_as_list(unit.get("acceptance_criteria")), start=1):
        text = str(criterion).strip()
        if not text:
            continue
        lowered = text.lower()
        if any(token in lowered for token in ["reject", "invalid", "auditable", "fixed", "precision", "maximum", "limit", "compatible"]):
            rules.append(
                {
                    "id": f"DQ-{job_id}-{index}",
                    "location": job_id,
                    "description": text,
                    "recommendation": "Generate validation and test assertions for this contract rule.",
                    "severity": "Medium",
                }
            )
    return rules


def _generic_plan_context_from_json_payload(filename: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    candidates: list[dict[str, Any]] = []
    for item in _walk_dict_items(payload):
        job_name = _first_mapping_text(
            item,
            ["job_id", "job", "job_name", "pipeline_id", "pipeline", "workflow", "program", "module", "component", "task"],
        )
        if not job_name:
            continue
        target_outputs = _target_outputs_from_mapping(item)
        note = _first_mapping_text(item, ["implementation_note", "logic", "transformation", "description", "migration_action", "action"])
        source_name = _first_mapping_text(item, ["source_job_name", "source", "source_name", "input", "inputs", "file", "table"])
        if not target_outputs and not note and not source_name:
            continue
        candidates.append(
            _generic_target_job(
                job_name=job_name,
                source_job_name=source_name or job_name,
                target_outputs=target_outputs,
                implementation_note=note or json.dumps(item, sort_keys=True)[:700],
                target_component=_first_mapping_text(item, ["target_component", "target", "output", "outputs", "table"]),
            )
        )
    return _generic_plan_context(filename, candidates, {}, source_payload=payload)


def _generic_plan_context_from_text(
    filename: str,
    content: str,
    migration_actions: dict[str, list[str]] | None = None,
) -> dict[str, Any] | None:
    candidates = _generic_jobs_from_markdown_tables(content)
    candidates.extend(_generic_jobs_from_headings(content))
    candidates.extend(_generic_jobs_from_labeled_lines(content))
    deduped = _dedupe_generic_jobs(candidates)
    return _generic_plan_context(filename, deduped, migration_actions or {}, source_text=content)


def _generic_plan_context(
    filename: str,
    jobs: list[dict[str, Any]],
    migration_actions: dict[str, list[str]],
    source_text: str | None = None,
    source_payload: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    if not jobs:
        return None
    pipeline_id = _safe_identifier_or_default(_text_title(source_text) or Path(filename).stem, "agent5_plan")
    actions_by_job = dict(migration_actions)
    transformations: list[dict[str, Any]] = []
    source_inventory: list[dict[str, Any]] = []
    quality_rules: list[dict[str, Any]] = []
    for job in jobs:
        job_id = str(job["job_id"])
        note = str(job.get("implementation_note") or "")
        target_outputs = _as_list(job.get("target_outputs"))
        actions_by_job.setdefault(job_id, [])
        if note:
            actions_by_job[job_id].append(note)
        transformations.append(
            {
                "name": job_id,
                "description": note or f"Implement target pipeline {job_id}.",
                "target_outputs": target_outputs,
                "pseudocode": _plan_pseudocode(job_id, note, target_outputs),
            }
        )
        source_inventory.append(
            {
                "name": job.get("source_job_name") or job_id,
                "type": job.get("source_type") or "legacy_migration_component",
                "target_outputs": target_outputs,
            }
        )
        quality_rules.extend(_quality_rules_from_text(job_id, note))

    if not quality_rules:
        quality_rules.append(
            {
                "id": "DQ-GENERIC-001",
                "location": pipeline_id,
                "description": "Validate required source rows and quarantine invalid or incomplete records before publishing.",
                "recommendation": "Generate explicit null, duplicate, and malformed-record quality checks per pipeline.",
                "severity": "Medium",
            }
        )

    return {
        "source_filename": filename,
        "document_type": "generic_migration_plan",
        "pipeline_id": pipeline_id,
        "pipeline_name": pipeline_id.replace("_", " ").title(),
        "pipeline_technical_mapping": [{"pipeline_id": pipeline_id, "target_jobs": jobs}],
        "transformation_logic": transformations[:80],
        "source_inventory": source_inventory[:80],
        "known_data_quality_issues": quality_rules[:80],
        "job_level_migration_actions": actions_by_job,
        "normalization_strategy": "generic_plan_job_inventory",
        "normalization_source": "json_payload" if source_payload is not None else "text_plan",
    }


def _walk_dict_items(value: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if isinstance(value, dict):
        if len(value) <= 40:
            items.append(value)
        for child in value.values():
            items.extend(_walk_dict_items(child))
    elif isinstance(value, list):
        for child in value:
            items.extend(_walk_dict_items(child))
    return items


def _first_mapping_text(item: dict[str, Any], keys: list[str]) -> str | None:
    normalized = {_normalize_key(key): value for key, value in item.items()}
    for key in keys:
        value = normalized.get(_normalize_key(key))
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, (int, float)):
            return str(value)
        if isinstance(value, list):
            text_values = [str(child).strip() for child in value if str(child).strip()]
            if text_values:
                return ", ".join(text_values[:6])
    return None


def _target_outputs_from_mapping(item: dict[str, Any]) -> list[str]:
    outputs: list[str] = []
    for key, value in item.items():
        normalized = _normalize_key(key)
        if any(token in normalized for token in ["target", "output", "dataset", "table", "entity"]):
            outputs.extend(_split_output_values(value))
    return _unique_texts(outputs)


def _generic_jobs_from_markdown_tables(content: str) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    lines = content.splitlines()
    index = 0
    while index < len(lines) - 1:
        header = lines[index].strip()
        separator = lines[index + 1].strip()
        if not (header.startswith("|") and separator.startswith("|") and set(separator.replace("|", "").strip()) <= {"-", ":"}):
            index += 1
            continue
        headers = [_normalize_key(cell) for cell in _split_markdown_row(header)]
        job_index = _first_header_index(headers, ["job", "pipeline", "workflow", "program", "module", "component", "task"])
        if job_index is None:
            index += 1
            continue
        row_index = index + 2
        while row_index < len(lines) and lines[row_index].strip().startswith("|"):
            cells = _split_markdown_row(lines[row_index])
            row = {headers[i]: cells[i].strip() for i in range(min(len(headers), len(cells)))}
            job_name = cells[job_index].strip() if job_index < len(cells) else ""
            if job_name:
                target_outputs = _target_outputs_from_table_row(row)
                note = _table_row_note(row)
                jobs.append(
                    _generic_target_job(
                        job_name=job_name,
                        source_job_name=_first_table_value(row, ["source", "input", "file", "table"]) or job_name,
                        target_outputs=target_outputs,
                        implementation_note=note,
                        target_component=_first_table_value(row, ["target", "output", "dataset", "entity"]) or job_name,
                    )
                )
            row_index += 1
        index = row_index
    return jobs


def _generic_jobs_from_headings(content: str) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    pattern = re.compile(
        r"^(?P<marks>#{2,6})\s*(?P<label>job|pipeline|workflow|program|module|component|task)\s*[:\-]?\s*(?P<name>.+?)\s*$",
        re.IGNORECASE | re.MULTILINE,
    )
    matches = list(pattern.finditer(content))
    for index, match in enumerate(matches):
        name = _clean_job_label(match.group("name"))
        if not name or _is_generic_plan_section_title(name):
            continue
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(content)
        section = content[start:end].strip()
        target_outputs = _target_outputs_from_text(section, name)
        jobs.append(
            _generic_target_job(
                job_name=name,
                source_job_name=name,
                target_outputs=target_outputs,
                implementation_note=_compact_note(section) or f"Implement target pipeline for {name}.",
                target_component=target_outputs[0] if target_outputs else name,
            )
        )
    return jobs


def _generic_jobs_from_labeled_lines(content: str) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    lines = content.splitlines()
    for index, raw_line in enumerate(lines):
        line = raw_line.strip(" -\t")
        match = re.match(
            r"(?P<label>job|pipeline|workflow|program|module|component|task)\s*(?:id|name)?\s*[:=]\s*(?P<name>[A-Za-z0-9_.\-/ ]{2,120})$",
            line,
            re.IGNORECASE,
        )
        if not match:
            continue
        name = _clean_job_label(match.group("name"))
        if not name or _is_generic_plan_section_title(name):
            continue
        surrounding = "\n".join(lines[index : min(len(lines), index + 8)])
        target_outputs = _target_outputs_from_text(surrounding, name)
        jobs.append(
            _generic_target_job(
                job_name=name,
                source_job_name=name,
                target_outputs=target_outputs,
                implementation_note=_compact_note(surrounding),
                target_component=target_outputs[0] if target_outputs else name,
            )
        )
    return jobs


def _generic_target_job(
    job_name: str,
    source_job_name: str,
    target_outputs: list[str],
    implementation_note: str,
    target_component: str | None = None,
    source_type: str = "legacy_migration_component",
    default_target_output: bool = True,
) -> dict[str, Any]:
    job_id = _safe_identifier_or_default(job_name, "target_job")
    outputs = _unique_texts(target_outputs or ([target_component or f"{job_id}_output"] if default_target_output else []))
    component = _safe_identifier_or_default(target_component or outputs[0] if outputs else job_id, f"{job_id}_target")
    return {
        "job_id": job_id,
        "source_job_name": source_job_name.strip() or job_name,
        "source_type": source_type or "legacy_migration_component",
        "target_component": component,
        "target_outputs": outputs,
        "implementation_note": _compact_note(implementation_note) or f"Implement migrated target logic for {job_name}.",
    }


def _dedupe_generic_jobs(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: dict[str, dict[str, Any]] = {}
    for job in jobs:
        job_id = str(job.get("job_id") or "")
        if not job_id:
            continue
        if job_id not in deduped:
            deduped[job_id] = job
            continue
        existing = deduped[job_id]
        existing["target_outputs"] = _unique_texts(_as_list(existing.get("target_outputs")) + _as_list(job.get("target_outputs")))
        existing["acceptance_criteria"] = _unique_texts(
            _as_list(existing.get("acceptance_criteria")) + _as_list(job.get("acceptance_criteria"))
        )
        existing["schema_refs"] = _unique_texts(_as_list(existing.get("schema_refs")) + _as_list(job.get("schema_refs")))
        existing["source_files"] = _unique_texts(_as_list(existing.get("source_files")) + _as_list(job.get("source_files")))
        existing["business_rule_ids"] = _unique_texts(
            _as_list(existing.get("business_rule_ids")) + _as_list(job.get("business_rule_ids"))
        )
        if len(str(job.get("implementation_note") or "")) > len(str(existing.get("implementation_note") or "")):
            existing["implementation_note"] = job.get("implementation_note")
    return list(deduped.values())


def _split_markdown_row(row: str) -> list[str]:
    return [cell.strip().replace("<br>", " ") for cell in row.strip().strip("|").split("|")]


def _first_header_index(headers: list[str], tokens: list[str]) -> int | None:
    for index, header in enumerate(headers):
        if any(token in header for token in tokens):
            return index
    return None


def _target_outputs_from_table_row(row: dict[str, str]) -> list[str]:
    outputs: list[str] = []
    for key, value in row.items():
        if any(token in key for token in ["target", "output", "dataset", "entity"]):
            outputs.extend(_split_output_values(value))
    return _unique_texts(outputs)


def _table_row_note(row: dict[str, str]) -> str:
    preferred: list[str] = []
    for key, value in row.items():
        if any(token in key for token in ["logic", "transform", "action", "description", "rule", "migration"]):
            preferred.append(value)
    return _compact_note(" ".join(preferred) or " ".join(row.values()))


def _first_table_value(row: dict[str, str], tokens: list[str]) -> str | None:
    for key, value in row.items():
        if any(token in key for token in tokens) and value.strip():
            return value.strip()
    return None


def _target_outputs_from_text(text: str, fallback_name: str) -> list[str]:
    outputs: list[str] = []
    for pattern in [
        r"(?:target\s+outputs?|outputs?|target\s+tables?|tables?|datasets?|entities?)\s*[:=]\s*(?P<value>[^\n;]+)",
        r"(?:write|publish|load|produce|create)\s+(?:to|into)?\s*`?(?P<value>[A-Za-z0-9_.-]{2,80})`?",
    ]:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            outputs.extend(_split_output_values(match.group("value")))
    return _unique_texts(outputs or [fallback_name])


def _split_output_values(value: Any) -> list[str]:
    if isinstance(value, list):
        values: list[str] = []
        for item in value:
            values.extend(_split_output_values(item))
        return values
    text = str(value or "")
    text = re.sub(r"[`'\"\[\]{}]", "", text)
    parts = re.split(r"\s*(?:,|/|\band\b|\bor\b|\||;)\s*", text, flags=re.IGNORECASE)
    return [_clean_job_label(part) for part in parts if _clean_job_label(part)]


def _quality_rules_from_text(job_id: str, text: str) -> list[dict[str, Any]]:
    lowered = text.lower()
    rules: list[dict[str, Any]] = []
    if any(token in lowered for token in ["null", "blank", "missing", "invalid"]):
        rules.append(
            {
                "id": f"DQ-{job_id}-nulls",
                "location": job_id,
                "description": "Plan mentions null, blank, missing, or invalid records.",
                "recommendation": "Generate explicit invalid-record filtering and quarantine handling.",
                "severity": "Medium",
            }
        )
    if any(token in lowered for token in ["duplicate", "dedupe", "latest", "rank", "sequence"]):
        rules.append(
            {
                "id": f"DQ-{job_id}-dedupe",
                "location": job_id,
                "description": "Plan mentions duplicate, latest-record, rank, or sequence handling.",
                "recommendation": "Generate deterministic windowing or deduplication logic.",
                "severity": "Medium",
            }
        )
    return rules


def _plan_pseudocode(job_id: str, note: str, target_outputs: list[Any]) -> str:
    output_line = ", ".join(str(output) for output in target_outputs) or job_id
    lines = [f"OUTPUT_TABLES = [{output_line}]", f"IMPLEMENT migrated transformation logic for {job_id}."]
    if note:
        lines.append(note)
    return "\n".join(lines)


def _text_title(content: str | None) -> str | None:
    if not content:
        return None
    for line in content.splitlines()[:25]:
        match = re.match(r"#\s+(.+)", line.strip())
        if match:
            return match.group(1).strip()
    return None


def _clean_job_label(value: str) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip(" `:;,.")
    text = re.sub(r"\s*\([^)]*\)\s*$", "", text).strip()
    if not text or text.lower() in {"n/a", "none", "unknown", "migration plan"}:
        return ""
    return text[:120]


def _is_generic_plan_section_title(value: str) -> bool:
    lowered = value.strip().lower()
    return lowered in {
        "inventory",
        "catalog",
        "list",
        "overview",
        "summary",
        "job level migration actions",
        "job-level migration actions",
        "level migration actions",
        "migration actions",
        "actions",
        "validation",
        "test plan",
    }


def _compact_note(value: str) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text[:900]


def _normalize_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def _safe_identifier_or_default(value: str | None, default: str) -> str:
    try:
        return _safe_identifier(value)
    except Agent5InputError:
        return _safe_identifier(default)


def _pipeline_contracts_from_fixed_structure(
    input_pipelines: list[dict[str, Any]],
    documents: list[SourceDocument],
    portfolio_pipeline_id: str,
    schedule: str,
    retries: int,
    infrastructure: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    fixed_pipelines = _extract_fixed_structure_pipelines(
        documents,
        portfolio_pipeline_id,
        schedule,
        retries,
        infrastructure,
    )
    existing_pipelines = input_pipelines or _extract_pipelines_from_documents(documents)
    if not fixed_pipelines:
        return _dedupe_pipeline_contracts(existing_pipelines, portfolio_pipeline_id)

    fixed_by_id = {str(pipeline["pipeline_id"]): pipeline for pipeline in fixed_pipelines}
    fixed_ids = set(fixed_by_id)
    merged_by_id: dict[str, dict[str, Any]] = {
        pipeline_id: dict(pipeline)
        for pipeline_id, pipeline in fixed_by_id.items()
    }
    passthrough: list[dict[str, Any]] = []

    for pipeline in existing_pipelines:
        if not isinstance(pipeline, dict):
            continue
        raw_pipeline_id = str(pipeline.get("pipeline_id") or "")
        canonical_id = _canonical_fixed_pipeline_id(raw_pipeline_id, fixed_ids)
        if canonical_id in fixed_by_id:
            enriched = dict(merged_by_id[canonical_id])
            enriched.update(
                {
                    key: value
                    for key, value in pipeline.items()
                    if key != "pipeline_id" and value not in (None, "", [], {})
                }
            )
            enriched["pipeline_id"] = canonical_id
            merged_by_id[canonical_id] = enriched
        elif raw_pipeline_id:
            passthrough.append(pipeline)

    return _dedupe_pipeline_contracts([*merged_by_id.values(), *passthrough], portfolio_pipeline_id)


def _canonical_fixed_pipeline_id(pipeline_id: str, fixed_ids: set[str]) -> str:
    if pipeline_id in fixed_ids:
        return pipeline_id
    if "__" in pipeline_id:
        suffix = pipeline_id.rsplit("__", 1)[-1]
        if suffix in fixed_ids:
            return suffix
    return pipeline_id


def _dedupe_pipeline_contracts(
    pipelines: list[dict[str, Any]],
    portfolio_pipeline_id: str,
) -> list[dict[str, Any]]:
    deduped: dict[str, dict[str, Any]] = {}
    for pipeline in pipelines:
        if not isinstance(pipeline, dict):
            continue
        raw_pipeline_id = str(pipeline.get("pipeline_id") or "")
        canonical_id = _strip_portfolio_prefix(raw_pipeline_id, portfolio_pipeline_id)
        if not canonical_id:
            continue
        existing = deduped.get(canonical_id)
        if existing is None or raw_pipeline_id == canonical_id:
            normalized = dict(pipeline)
            normalized["pipeline_id"] = canonical_id
            deduped[canonical_id] = normalized
    portfolio_id = _safe_identifier_or_default(portfolio_pipeline_id, "portfolio")
    if len(deduped) > 1 and portfolio_id in deduped:
        deduped.pop(portfolio_id, None)
    return list(deduped.values())


def _strip_portfolio_prefix(pipeline_id: str, portfolio_pipeline_id: str) -> str:
    if "__" in pipeline_id:
        return pipeline_id.rsplit("__", 1)[-1]
    safe_portfolio = _safe_identifier_or_default(portfolio_pipeline_id, "portfolio")
    prefix = f"{safe_portfolio}_"
    return pipeline_id[len(prefix):] if pipeline_id.startswith(prefix) else pipeline_id


def _extract_fixed_structure_pipelines(
    documents: list[SourceDocument],
    portfolio_pipeline_id: str,
    schedule: str,
    retries: int,
    infrastructure: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    contexts = _json_document_payloads(documents)
    target_jobs = _fixed_target_jobs(contexts)
    if not target_jobs:
        return []

    capabilities = _business_capabilities_by_output(contexts)
    transformations = _technical_items_by_output(
        contexts,
        ["column_level_lineage", "transformation_logic", "transformation_step_catalog"],
    )
    dq_issues = _technical_items_by_output(contexts, ["known_data_quality_issues"])
    migration_actions = _migration_actions_by_job(contexts)
    schema_definitions = _first_list_value(contexts, "schema_definitions")
    source_inventory = _first_list_value(contexts, "source_inventory")
    all_target_outputs = _all_fixed_target_outputs(target_jobs)

    pipelines: list[dict[str, Any]] = []
    for job in target_jobs:
        if not isinstance(job, dict) or not job.get("job_id"):
            continue
        pipeline_id = _safe_identifier(str(job["job_id"]))
        target_outputs = [str(value) for value in _as_list(job.get("target_outputs")) if str(value).strip()]
        target_defaults = _pipeline_target_defaults(
            pipeline_id=pipeline_id,
            portfolio_pipeline_id=portfolio_pipeline_id,
            target_outputs=target_outputs,
            infrastructure=infrastructure or {},
        )
        capability = _matching_capability(target_outputs, capabilities)
        pipeline_name = (
            str(capability.get("name"))
            if capability and capability.get("name")
            else str(job.get("target_component") or pipeline_id).replace("_", " ").title()
        )
        acceptance_criteria = (
            _unique_texts(_as_list(capability.get("acceptance_criteria")) + _as_list(job.get("acceptance_criteria")))
            if capability
            else _unique_texts(_as_list(job.get("acceptance_criteria")))
        )
        matching_transformations = _items_matching_outputs(transformations, target_outputs)
        matching_quality_rules = _items_matching_outputs(dq_issues, target_outputs) or [
            issue
            for issue in dq_issues
            if isinstance(issue, dict) and str(issue.get("location") or "").lower() in {pipeline_id, str(job.get("source_job_name") or "").lower()}
        ]
        job_migration_actions = migration_actions.get(pipeline_id, [])
        pipeline_source_inventory = _items_matching_outputs(source_inventory, target_outputs) or [
            item
            for item in source_inventory
            if isinstance(item, dict)
            and str(item.get("name") or item.get("source") or "").lower()
            in {pipeline_id, str(job.get("source_job_name") or "").lower()}
        ] or source_inventory
        migration_ir = build_pipeline_migration_ir(
            pipeline_id=pipeline_id,
            source_job_name=str(job.get("source_job_name") or job.get("job_id") or pipeline_id),
            pipeline_name=pipeline_name,
            target_outputs=target_outputs,
            implementation_note=str(job.get("implementation_note") or ""),
            acceptance_criteria=acceptance_criteria,
            transformations=matching_transformations,
            quality_rules=matching_quality_rules,
            migration_actions=job_migration_actions,
            source_inventory=pipeline_source_inventory,
            schema_definitions=schema_definitions,
            all_target_outputs=all_target_outputs,
            all_transformations=transformations,
        )
        pipelines.append(
            {
                "pipeline_id": pipeline_id,
                "pipeline_name": pipeline_name,
                "parent_pipeline_id": portfolio_pipeline_id,
                "source_job_name": job.get("source_job_name") or job.get("job_id"),
                "source_type": job.get("source_type"),
                "target_component": job.get("target_component"),
                "target_outputs": target_outputs,
                "implementation_note": job.get("implementation_note"),
                "acceptance_criteria": acceptance_criteria,
                "transformations": matching_transformations,
                "quality_rules": matching_quality_rules,
                "migration_actions": job_migration_actions,
                "migration_ir": migration_ir,
                "logic_fidelity": migration_ir.get("confidence"),
                "missing_logic": migration_ir.get("missing_logic", []),
                "runtime_interface": "PySpark",
                "schedule": schedule,
                "retries": retries,
                "sources": pipeline_source_inventory,
                "schema_definitions": schema_definitions,
                "target": target_defaults,
            }
        )
    return pipelines


def _build_orchestration_spec(
    pipeline_id: str,
    pipelines: list[dict[str, Any]],
    schedule: str,
    retries: int,
) -> dict[str, Any]:
    task_graph: list[dict[str, Any]] = []
    reconciliation_tasks: list[dict[str, Any]] = []
    for pipeline in pipelines:
        child_id = str(pipeline.get("pipeline_id") or pipeline_id)
        tasks = [
            {"task_id": f"{child_id}_ingest", "type": "ingest"},
            {"task_id": f"{child_id}_transform", "type": "dataproc_pyspark", "depends_on": [f"{child_id}_ingest"]},
            {"task_id": f"{child_id}_reconcile", "type": "reconcile", "depends_on": [f"{child_id}_transform"]},
            {"task_id": f"{child_id}_validate", "type": "validate", "depends_on": [f"{child_id}_reconcile"]},
            {"task_id": f"{child_id}_publish", "type": "publish", "depends_on": [f"{child_id}_validate"]},
        ]
        task_graph.extend(tasks)
        migration_ir = pipeline.get("migration_ir") if isinstance(pipeline.get("migration_ir"), dict) else {}
        for metric in migration_ir.get("reconciliation_metrics", []):
            reconciliation_tasks.append(
                {
                    "task_id": f"{child_id}_reconcile_{_safe_identifier(str(metric))}",
                    "pipeline_id": child_id,
                    "metric": str(metric),
                    "depends_on": [f"{child_id}_transform"],
                }
            )
    return {
        "task_graph": task_graph,
        "reconciliation_tasks": reconciliation_tasks,
        "alerting": {"severity": "warning", "channels": []},
        "sla": {"dag": None, "task": None},
        "backfill_policy": {"catchup": False, "max_active_runs": 1},
        "retry_policy": {"retries": retries, "backoff": "exponential"},
        "schedule": schedule,
    }


def _build_infrastructure_spec(
    pipeline_id: str,
    pipelines: list[dict[str, Any]],
    infrastructure: dict[str, Any],
) -> dict[str, Any]:
    warehouse_schemas: list[dict[str, Any]] = []
    pii_columns: list[dict[str, str]] = []
    for pipeline in pipelines:
        child_id = str(pipeline.get("pipeline_id") or pipeline_id)
        migration_ir = pipeline.get("migration_ir") if isinstance(pipeline.get("migration_ir"), dict) else {}
        for target in migration_ir.get("targets", []):
            if not isinstance(target, dict):
                continue
            columns = [column for column in target.get("columns", []) if isinstance(column, dict)]
            warehouse_schemas.append(
                {
                    "pipeline_id": child_id,
                    "table": target.get("name") or child_id,
                    "columns": columns,
                }
            )
            for column in columns:
                name = str(column.get("name") or "")
                if any(token in name.lower() for token in ["name", "surname", "email", "phone", "customer"]):
                    pii_columns.append({"pipeline_id": child_id, "column": name, "classification": "pii"})
    return {
        "compute": infrastructure.get("dataproc_cluster", {}),
        "orchestration_env": infrastructure.get("orchestration_env", {}),
        "storage": infrastructure.get("gcs_buckets", {}),
        "warehouse_schemas": warehouse_schemas,
        "secrets": infrastructure.get("secrets", []),
        "governance": {"pii_columns": pii_columns, "policy_tags": infrastructure.get("policy_tags", [])},
        "quarantine": {"dataset": f"{_safe_identifier(pipeline_id)}_quarantine"},
        "reconciliation_dataset": {"dataset": f"{_safe_identifier(pipeline_id)}_reconciliation"},
        "monitoring": infrastructure.get("monitoring", {}),
        "iam": infrastructure.get("iam", {}),
        "network": infrastructure.get("network", {}),
    }


def _all_fixed_target_outputs(target_jobs: list[dict[str, Any]]) -> list[str]:
    outputs: list[str] = []
    seen: set[str] = set()
    for job in target_jobs:
        if not isinstance(job, dict):
            continue
        for output in _as_list(job.get("target_outputs")):
            text = str(output).strip()
            if text and text.lower() not in seen:
                seen.add(text.lower())
                outputs.append(text)
    return outputs


def _pipeline_target_defaults(
    pipeline_id: str,
    portfolio_pipeline_id: str,
    target_outputs: list[str],
    infrastructure: dict[str, Any],
) -> dict[str, Any]:
    safe_portfolio = portfolio_pipeline_id.replace("_", "-").lower()
    project_id = str(infrastructure.get("project_id") or "demo-data-platform")
    dataset = _safe_bigquery_identifier(str(infrastructure.get("bigquery_dataset") or f"{portfolio_pipeline_id}_curated"))
    buckets = infrastructure.get("gcs_buckets") if isinstance(infrastructure.get("gcs_buckets"), dict) else {}
    raw_bucket = str(buckets.get("raw") or f"{safe_portfolio}-raw")
    processed_bucket = str(buckets.get("processed") or f"{safe_portfolio}-processed")
    code_bucket = str(buckets.get("code") or f"{safe_portfolio}-code")
    temp_bucket = str(buckets.get("temp") or f"{safe_portfolio}-temp")
    table_name = _safe_bigquery_identifier(target_outputs[0] if target_outputs else pipeline_id)
    return {
        "target_outputs": target_outputs,
        "project_id": project_id,
        "bigquery_dataset": dataset,
        "bigquery_table": f"{project_id}:{dataset}.{table_name}",
        "processed_output": f"gs://{processed_bucket}/{table_name}/",
        "raw_input": f"gs://{raw_bucket}/{pipeline_id}/",
        "code_uri": f"gs://{code_bucket}/jobs/{pipeline_id}_job.py",
        "bigquery_temp_bucket": temp_bucket,
    }


def _safe_bigquery_identifier(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", (value or "").strip()).strip("_")
    return (cleaned or "agent5_output").lower()


def _json_document_payloads(documents: list[SourceDocument]) -> list[dict[str, Any]]:
    payloads: list[dict[str, Any]] = []
    for document in documents:
        try:
            payload = json.loads(document.content)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            payloads.append(payload)
    return payloads


def _fixed_target_jobs(contexts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    portfolio_contexts = [
        context
        for context in contexts
        if context.get("normalization_strategy") == "generic_portfolio_job_inventory"
        or context.get("document_type") == "generic_portfolio_build_context"
    ]
    authoritative_contexts = portfolio_contexts or [
        context for context in contexts if _has_explicit_target_job_mapping(context)
    ]
    source_contexts = authoritative_contexts or contexts
    merged: dict[str, dict[str, Any]] = {}
    for context in source_contexts:
        mappings = context.get("pipeline_technical_mapping")
        for mapping in _as_list(mappings):
            if isinstance(mapping, dict) and isinstance(mapping.get("target_jobs"), list):
                for job in mapping["target_jobs"]:
                    if not isinstance(job, dict):
                        continue
                    job_id = _safe_identifier_or_default(str(job.get("job_id") or job.get("source_job_name") or ""), "target_job")
                    enriched = dict(merged.get(job_id, {}))
                    enriched.update({key: value for key, value in job.items() if value not in (None, "", [], {})})
                    enriched["job_id"] = job_id
                    enriched["target_outputs"] = _unique_texts(
                        _as_list(merged.get(job_id, {}).get("target_outputs")) + _as_list(job.get("target_outputs"))
                    )
                    merged[job_id] = enriched
    return list(merged.values())


def _has_explicit_target_job_mapping(context: dict[str, Any]) -> bool:
    for mapping in _as_list(context.get("pipeline_technical_mapping")):
        if isinstance(mapping, dict) and isinstance(mapping.get("target_jobs"), list):
            if any(isinstance(job, dict) and job.get("source_job_name") and job.get("target_outputs") for job in mapping["target_jobs"]):
                return True
    return False


def _business_capabilities_by_output(contexts: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    capabilities: dict[str, dict[str, Any]] = {}
    for context in contexts:
        for capability in _as_list(context.get("business_capabilities")):
            if not isinstance(capability, dict):
                continue
            for output in _as_list(capability.get("source_outputs")):
                capabilities[str(output).lower()] = capability
    return capabilities


def _technical_items_by_output(contexts: list[dict[str, Any]], keys: list[str]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for context in contexts:
        for key in keys:
            for item in _as_list(context.get(key)):
                if isinstance(item, dict):
                    items.append(item)
    return items


def _migration_actions_by_job(contexts: list[dict[str, Any]]) -> dict[str, list[str]]:
    actions: dict[str, list[str]] = {}
    for context in contexts:
        raw_actions = context.get("job_level_migration_actions")
        if not isinstance(raw_actions, dict):
            continue
        for job_id, job_actions in raw_actions.items():
            actions[_safe_identifier(str(job_id))] = [str(action) for action in _as_list(job_actions)]
    return actions


def _matching_capability(target_outputs: list[str], capabilities: dict[str, dict[str, Any]]) -> dict[str, Any]:
    for output in target_outputs:
        capability = capabilities.get(output.lower())
        if capability:
            return capability
    return {}


def _items_matching_outputs(items: list[dict[str, Any]], target_outputs: list[str]) -> list[dict[str, Any]]:
    if not target_outputs:
        return []
    lowered_outputs = {output.lower() for output in target_outputs}
    matched: list[dict[str, Any]] = []
    for item in items:
        serialized = json.dumps(item, sort_keys=True).lower()
        if any(output in serialized for output in lowered_outputs):
            matched.append(item)
    return matched


def _first_list_value(contexts: list[dict[str, Any]], key: str) -> list[Any]:
    for context in contexts:
        value = context.get(key)
        if isinstance(value, list):
            return value[:20]
    return []


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _extract_migration_plan_job_actions(content: str) -> dict[str, list[str]]:
    actions: dict[str, list[str]] = {}
    current_job_id: str | None = None
    in_job_section = False
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if re.match(r"#{2,}\s+Job-level migration actions", line, re.IGNORECASE):
            in_job_section = True
            continue
        if in_job_section and line.startswith("### "):
            break
        if not in_job_section:
            continue
        heading_match = re.match(r"-\s+`(?P<job_id>[^`]+)`\s*(?:[-—:]\s*)?(?P<title>.*)", line)
        if heading_match:
            current_job_id = _safe_identifier(heading_match.group("job_id"))
            title = heading_match.group("title").strip(" :-—")
            actions[current_job_id] = [title] if title else []
            continue
        if current_job_id and line.startswith("- "):
            actions.setdefault(current_job_id, []).append(line[2:].strip())
    return actions


def _normalize_gcs_bucket_name(name: str, pipeline_id: str, bucket_role: str) -> str:
    value = (name or "").strip().lower().replace("_", "-")
    value = re.sub(r"[^a-z0-9.-]+", "-", value).strip(".-")
    if not value:
        value = f"{pipeline_id.replace('_', '-')}-{bucket_role}"
    return value


def _build_repair_plan(validation_results: list[ValidationResult], attempt_number: int) -> dict[str, Any]:
    failures = gate_blocking_failures(validation_results)
    target_artifacts = sorted({_artifact_scope_for_failure(result) for result in failures})
    return {
        "attempt": attempt_number,
        "strategy": "targeted_repair",
        "target_artifacts": [artifact for artifact in target_artifacts if artifact != "unknown"],
        "failed_checks": [result.check_name for result in failures],
        "failure_messages": [result.message for result in failures],
    }


def _artifact_scope_for_failure(result: ValidationResult) -> str:
    if result.path:
        lower_path = result.path.lower()
        if "/dags/" in lower_path or "\\dags\\" in lower_path:
            return "airflow_dag"
        if "/pyspark/" in lower_path or "\\pyspark\\" in lower_path:
            return "pyspark_job"
        if "/terraform/" in lower_path or "\\terraform\\" in lower_path:
            return "terraform"
        if "/tests/" in lower_path or "\\tests\\" in lower_path:
            return "pytest_tests"
        if "developer_notes" in lower_path:
            return "developer_notes"
    check_name = result.check_name
    if check_name.startswith("dag_"):
        return "airflow_dag"
    if check_name.startswith("pyspark_"):
        return "pyspark_job"
    if check_name.startswith("terraform_"):
        return "terraform"
    if check_name.startswith("tests_"):
        return "pytest_tests"
    return "unknown"


def _recommended_action(validation_results: list[ValidationResult], gate: str) -> str:
    if gate == "PASS":
        return "ACCEPTABLE_FOR_REVIEW"
    failed_names = {result.check_name for result in validation_results if result.status == "FAIL"}
    if any(name.startswith("input_") or "contract" in name for name in failed_names):
        return "NEEDS_UPSTREAM_REVIEW"
    return "NEEDS_AGENT5_RERUN"


def _decode_text(file: UploadedMockFile) -> str | None:
    try:
        return file.content.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _classify_document(filename: str, content: str) -> str:
    lower = f"{filename}\n{content[:1000]}".lower()
    if "technical specification" in lower or "tech spec" in lower:
        return "technical_specification"
    if "functional specification" in lower or "functional spec" in lower:
        return "functional_specification"
    if "future-state" in lower or "future state" in lower:
        return "future_state_brief"
    if "migration plan" in lower or "architecture" in lower:
        return "migration_plan"
    if filename.lower().endswith(".json"):
        return "structured_mock_input"
    return "supporting_context"


def _truncate(content: str, limit: int) -> str:
    if len(content) <= limit:
        return content
    return content[:limit] + "\n...[truncated by Agent 5 input loader]..."
