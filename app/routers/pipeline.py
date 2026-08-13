from __future__ import annotations

import asyncio
import io
import json
import os
import shutil
import zipfile
from datetime import datetime, timezone
from enum import Enum
import logging
import time
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.Agents.orchestrator.bootstrap import (
    BootstrapOptions,
    create_initial_state,
    get_entry_node_for_state,
)
from app.Agents.orchestrator.config import GateID, load_orchestrator_config
from app.Agents.orchestrator.errors import record_error
from app.Agents.orchestrator.graph import build_orchestrator_graph
from app.Agents.orchestrator.gates import (
    GateDecision,
    ReviewAmendment,
    apply_gate_decision,
)
from app.Agents.orchestrator.hitl import (
    ReviewArtifact,
    allowed_feedback_impacts_for_gate,
    classify_reviewer_feedback,
    current_pending_gate,
    latest_rework_instruction,
    review_artifacts_for_gate,
    review_scope_for_gate,
)
from app.Agents.orchestrator.open_questions import (
    answer_open_question,
    refresh_open_questions_for_node,
)
from app.Agents.orchestrator.persistence import (
    load_state,
    redact_source_credentials,
    save_hitl_log,
    save_state,
)
from app.Agents.orchestrator.routing import route_after_gate
from app.Agents.orchestrator.run_logging import append_run_log
from app.mmis_global_state import (
    AgentName,
    DecisionType,
    ExecutionMode,
    FeedbackImpact,
    GateStatus,
    MacroReviewPhase,
    MMISGlobalState,
    OpenQuestionRecord,
    OpenQuestionStatus,
    PipelineRunEvent,
    RunStatus,
)


router = APIRouter(prefix="/pipeline", tags=["pipeline"])
logger = logging.getLogger(__name__)

RESUME_LOCK_FILENAME = ".resume.lock"
RESUME_LOCK_STALE_SECONDS = 30 * 60
API_PROCESS_STARTED_AT = time.time()


class PublicGateID(str, Enum):
    HUMAN_GATEWAY = "human_gateway"
    MACRO_REVIEW_GATEWAY = "macro_review_gateway"
    AGENT_4_REVIEW = "agent_4_review"


class PipelineStartRequest(BaseModel):
    run_id: Optional[str] = None
    thread_id: Optional[str] = None
    mode: Optional[ExecutionMode] = None
    entry_agent: AgentName = AgentName.AGENT_1
    stop_after_agent: Optional[AgentName] = None
    target_config: dict[str, Any] = Field(default_factory=dict)
    trace_context: dict[str, Any] = Field(default_factory=dict)
    invoked_by: Optional[str] = None


class PipelineStartResponse(BaseModel):
    run_id: str
    thread_id: Optional[str]
    status: str
    entry_node: str
    workspace_path: Optional[str]
    state_path: str
    artifact_refs: dict[str, Optional[str]] = Field(default_factory=dict)
    errors: list[dict[str, Any]] = Field(default_factory=list)


class PipelineStatusResponse(BaseModel):
    run_id: str
    thread_id: Optional[str]
    status: str
    mode: str
    entry_agent: str
    stop_after_agent: Optional[str]
    workspace_path: Optional[str]
    gates: dict[str, Any]
    errors: list[dict[str, Any]]
    artifact_refs: dict[str, Optional[str]]
    state: dict[str, Any]


class PipelineListResponse(BaseModel):
    pipelines: list[PipelineStatusResponse] = Field(default_factory=list)


class PipelineDeleteResponse(BaseModel):
    deleted: bool
    run_id: str
    workspace_path: str


class HitlCurrentResponse(BaseModel):
    run_id: str
    status: str
    pending: bool
    gate_id: Optional[str] = None
    gate_status: Optional[str] = None
    review_phase: Optional[str] = None
    created_at: Optional[str] = None
    review_scope: list[str] = Field(default_factory=list)
    review_artifacts: list[ReviewArtifact] = Field(default_factory=list)
    allowed_decisions: list[str] = Field(default_factory=list)
    feedback_impacts: list[str] = Field(default_factory=list)
    open_questions: list[OpenQuestionRecord] = Field(default_factory=list)
    latest_rework_instruction: Optional[dict[str, Any]] = None
    message: str


class FeedbackClassificationRequest(BaseModel):
    feedback: str
    gate_id: Optional[PublicGateID] = None
    review_phase: Optional[MacroReviewPhase] = None


class FeedbackClassificationResponse(BaseModel):
    run_id: str
    gate_id: str
    review_phase: Optional[str] = None
    suggested_decision_type: str
    suggested_feedback_impact: str
    suggested_target_agent: str
    confidence: float
    matched_keywords: list[str] = Field(default_factory=list)
    rationale: str


class HitlOpenQuestionAnswer(BaseModel):
    question_id: str
    answer: str
    status: OpenQuestionStatus = OpenQuestionStatus.ANSWERED
    notes: Optional[str] = None


class GateDecisionRequest(BaseModel):
    decision_type: DecisionType
    reviewer: str
    feedback_impact: Optional[FeedbackImpact] = None
    notes: Optional[str] = None
    amendments: list[ReviewAmendment] = Field(default_factory=list)
    open_question_answers: list[HitlOpenQuestionAnswer] = Field(default_factory=list)
    target_agent: Optional[AgentName] = None


class GateDecisionResponse(BaseModel):
    run_id: str
    gate_id: str
    status: str
    gate_status: str
    review_phase: Optional[str]
    pipeline_status: str
    decision: str
    target_agent: Optional[str]
    next_node: str
    resume_required: bool
    next_action: str
    message: str
    state_path: str


class ResumeResponse(BaseModel):
    run_id: str
    status: str
    next_node: str
    state_path: str
    artifact_refs: dict[str, Optional[str]] = Field(default_factory=dict)
    errors: list[dict[str, Any]] = Field(default_factory=list)


class PipelineArtifactResponse(BaseModel):
    artifact_key: str
    artifact_ref: str
    content_type: str
    content: Any


class PipelineArtifactUpdateRequest(BaseModel):
    content: str


class SourceSnippetResponse(BaseModel):
    file_id: str
    file_path: str
    start_line: int
    end_line: int
    content: str


class StreamCursor:
    def __init__(self) -> None:
        self.history_keys: set[str] = set()
        self.artifact_refs: set[str] = set()
        self.trace_offsets: dict[str, int] = {}
        self.last_status: Optional[str] = None


ACTIVE_DELETE_BLOCKED_STATUSES: set[RunStatus] = {
    RunStatus.ANALYSING,
    RunStatus.DESIGNING,
    RunStatus.DOCUMENTING,
    RunStatus.GENERATING,
    RunStatus.INGESTING,
    RunStatus.INITIALISED,
    RunStatus.PLANNING,
}


@router.get("", response_model=PipelineListResponse)
def list_pipelines(
    limit: int = Query(100, ge=1, le=500),
) -> PipelineListResponse:
    config = load_orchestrator_config()
    workspace_root = config.workspace_root

    if not workspace_root.exists():
        return PipelineListResponse()

    persisted_states: list[tuple[float, MMISGlobalState]] = []
    for state_path in workspace_root.glob("*/state.json"):
        run_id = state_path.parent.name
        try:
            _validate_run_id(run_id)
            state = load_state(state_path)
            if _reconcile_recoverable_state(state):
                save_state(state)
            _validate_run_id(state.run_id)
        except Exception:
            continue

        try:
            updated_at = state_path.stat().st_mtime
        except OSError:
            updated_at = 0
        persisted_states.append((updated_at, state))

    persisted_states.sort(key=lambda item: item[0], reverse=True)

    return PipelineListResponse(
        pipelines=[
            _status_response(state)
            for _, state in persisted_states[:limit]
        ],
    )


@router.post("/start", response_model=PipelineStartResponse)
async def start_pipeline(request: PipelineStartRequest) -> PipelineStartResponse:
    request_started_at = time.perf_counter()
    logger.info(
        "event=pipeline_start_requested run_id=%s entry_agent=%s stop_after_agent=%s source_system=%s pipeline_name=%s",
        request.run_id,
        request.entry_agent.value,
        request.stop_after_agent.value if request.stop_after_agent else None,
        request.target_config.get("source_system"),
        request.target_config.get("pipeline_name"),
    )
    config = load_orchestrator_config()
    state = create_initial_state(
        BootstrapOptions(
            run_id=request.run_id,
            thread_id=request.thread_id,
            mode=request.mode,
            entry_agent=request.entry_agent,
            stop_after_agent=request.stop_after_agent,
            target_config=request.target_config,
            trace_context=request.trace_context,
            invoked_by=request.invoked_by,
        ),
        config=config,
    )
    entry_node = get_entry_node_for_state(state)
    logger.info(
        "event=pipeline_bootstrapped run_id=%s thread_id=%s entry_node=%s workspace_path=%s",
        state.run_id,
        state.thread_id,
        entry_node,
        state.workspace_path,
    )
    append_run_log(
        state,
        "pipeline_start_requested",
        entry_agent=request.entry_agent.value,
        stop_after_agent=request.stop_after_agent.value if request.stop_after_agent else None,
        source_system=request.target_config.get("source_system"),
        pipeline_name=request.target_config.get("pipeline_name"),
    )
    append_run_log(
        state,
        "pipeline_bootstrapped",
        thread_id=state.thread_id,
        entry_node=entry_node,
        workspace_path=state.workspace_path,
    )
    state_path = save_state(state)
    save_hitl_log(state)

    try:
        state = await _run_graph_from_state(state, entry_node=entry_node)
    except Exception as exc:
        logger.error(
            "event=pipeline_start_graph_failed run_id=%s entry_node=%s error_type=%s error=%s",
            state.run_id,
            entry_node,
            type(exc).__name__,
            exc,
            exc_info=True,
        )
        append_run_log(
            state,
            "pipeline_start_graph_failed",
            entry_node=entry_node,
            error_type=type(exc).__name__,
            error=str(exc),
        )
        state = record_error(state, exc, node_name=entry_node)
    state_path = save_state(state)
    save_hitl_log(state)
    logger.info(
        "event=pipeline_start_completed run_id=%s status=%s duration_ms=%s gates=%s artifact_refs=%s errors=%s state_path=%s",
        state.run_id,
        state.status.value,
        int((time.perf_counter() - request_started_at) * 1000),
        list(state.gates.keys()),
        _present_artifact_ref_keys(state),
        len(state.errors),
        state_path,
    )
    append_run_log(
        state,
        "pipeline_start_completed",
        status=state.status.value,
        duration_ms=int((time.perf_counter() - request_started_at) * 1000),
        gates=list(state.gates.keys()),
        artifact_refs=_present_artifact_ref_keys(state),
        errors=len(state.errors),
        state_path=str(state_path),
    )

    return PipelineStartResponse(
        run_id=state.run_id,
        thread_id=state.thread_id,
        status=state.status.value,
        entry_node=entry_node,
        workspace_path=state.workspace_path,
        state_path=str(state_path),
        artifact_refs=_artifact_refs(state),
        errors=state.model_dump(mode="json")["errors"],
    )


@router.get("/{run_id}/status", response_model=PipelineStatusResponse)
def get_pipeline_status(run_id: str) -> PipelineStatusResponse:
    state = _load_state_for_run(run_id)
    logger.info(
        "event=pipeline_status_requested run_id=%s status=%s gates=%s artifact_refs=%s errors=%s",
        state.run_id,
        state.status.value,
        list(state.gates.keys()),
        _present_artifact_ref_keys(state),
        len(state.errors),
    )
    append_run_log(
        state,
        "pipeline_status_requested",
        status=state.status.value,
        gates=list(state.gates.keys()),
        artifact_refs=_present_artifact_ref_keys(state),
        errors=len(state.errors),
    )
    return _status_response(state)


@router.delete("/{run_id}", response_model=PipelineDeleteResponse)
def delete_pipeline(
    run_id: str,
    force: bool = Query(False),
) -> PipelineDeleteResponse:
    workspace_path = _workspace_path_for_run(run_id)
    state_path = workspace_path / "state.json"

    if not workspace_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"No workspace found for run_id '{run_id}'",
        )

    if state_path.exists():
        state = load_state(state_path)
        if state.status in ACTIVE_DELETE_BLOCKED_STATUSES and not force:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Run '{run_id}' is currently {state.status.value}. "
                    "Use force=true only when the run is stale or you intentionally want to remove an active workspace."
                ),
            )

    try:
        shutil.rmtree(workspace_path)
    except OSError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Unable to delete workspace for run_id '{run_id}'",
        ) from exc

    return PipelineDeleteResponse(
        deleted=True,
        run_id=run_id,
        workspace_path=str(workspace_path),
    )


@router.get("/{run_id}/artifacts/by-ref", response_model=PipelineArtifactResponse)
def get_pipeline_artifact_by_ref(
    run_id: str,
    artifact_ref: str = Query(..., min_length=1),
    artifact_key: str = Query("review_artifact", min_length=1),
) -> PipelineArtifactResponse:
    state = _load_state_for_run(run_id)
    return _artifact_response_for_ref(state, artifact_key, artifact_ref)


@router.post("/{run_id}/artifacts/by-ref", response_model=PipelineArtifactResponse)
@router.patch("/{run_id}/artifacts/by-ref", response_model=PipelineArtifactResponse)
def update_pipeline_artifact_by_ref(
    run_id: str,
    request: PipelineArtifactUpdateRequest,
    artifact_ref: str = Query(..., min_length=1),
    artifact_key: str = Query("review_artifact", min_length=1),
) -> PipelineArtifactResponse:
    state = _load_state_for_run(run_id)
    return _update_markdown_artifact_response_for_ref(state, artifact_key, artifact_ref, request.content)


@router.get("/{run_id}/artifacts/final-package.zip")
def download_pipeline_final_package(run_id: str) -> StreamingResponse:
    state = _load_state_for_run(run_id)
    package_files = _final_package_files(state)

    if not package_files:
        raise HTTPException(
            status_code=404,
            detail=f"No generated final package artifacts found for run_id '{run_id}'",
        )

    archive = io.BytesIO()
    with zipfile.ZipFile(archive, mode="w", compression=zipfile.ZIP_DEFLATED) as zip_file:
        for artifact_path, archive_name in package_files:
            zip_file.write(artifact_path, archive_name)

    archive.seek(0)
    filename = f"{state.run_id}-agent5-generated-artifacts.zip"
    return StreamingResponse(
        archive,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{run_id}/artifacts/{artifact_key}", response_model=PipelineArtifactResponse)
def get_pipeline_artifact(run_id: str, artifact_key: str) -> PipelineArtifactResponse:
    state = _load_state_for_run(run_id)
    refs = _artifact_refs(state)
    artifact_ref = refs.get(artifact_key)

    if not artifact_ref:
        raise HTTPException(
            status_code=404,
            detail=f"No artifact ref '{artifact_key}' found for run_id '{run_id}'",
        )

    return _artifact_response_for_ref(state, artifact_key, artifact_ref)


@router.post("/{run_id}/artifacts/{artifact_key}", response_model=PipelineArtifactResponse)
@router.patch("/{run_id}/artifacts/{artifact_key}", response_model=PipelineArtifactResponse)
def update_pipeline_artifact(
    run_id: str,
    artifact_key: str,
    request: PipelineArtifactUpdateRequest,
) -> PipelineArtifactResponse:
    state = _load_state_for_run(run_id)
    refs = _artifact_refs(state)
    artifact_ref = refs.get(artifact_key)

    if not artifact_ref:
        raise HTTPException(
            status_code=404,
            detail=f"No artifact ref '{artifact_key}' found for run_id '{run_id}'",
        )

    return _update_markdown_artifact_response_for_ref(state, artifact_key, artifact_ref, request.content)


def _artifact_response_for_ref(
    state: MMISGlobalState,
    artifact_key: str,
    artifact_ref: str,
) -> PipelineArtifactResponse:
    artifact_path = _resolve_artifact_path(state, artifact_ref)
    if not artifact_path.exists() or not artifact_path.is_file():
        raise HTTPException(
            status_code=404,
            detail=f"Artifact '{artifact_key}' does not exist on disk yet",
        )

    try:
        if artifact_path.suffix.lower() == ".json":
            content: Any = json.loads(artifact_path.read_text(encoding="utf-8"))
            content_type = "json"
        else:
            content = artifact_path.read_text(encoding="utf-8")
            content_type = "text"
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=415,
            detail=f"Artifact '{artifact_key}' is not readable as text",
        ) from exc
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Artifact '{artifact_key}' is not valid JSON",
        ) from exc

    return PipelineArtifactResponse(
        artifact_key=artifact_key,
        artifact_ref=artifact_ref,
        content_type=content_type,
        content=content,
    )


def _final_package_files(state: MMISGlobalState) -> list[tuple[Path, str]]:
    workspace_root = _state_workspace_root(state)
    package_files: list[tuple[Path, str]] = []
    seen_paths: set[Path] = set()

    def add_artifact_ref(artifact_ref: str | None) -> None:
        if not artifact_ref:
            return
        try:
            artifact_path = _resolve_artifact_path(state, artifact_ref)
        except HTTPException:
            return
        if not artifact_path.exists() or not artifact_path.is_file():
            return
        resolved_path = artifact_path.resolve()
        if resolved_path in seen_paths:
            return
        seen_paths.add(resolved_path)
        package_files.append((resolved_path, _zip_archive_name(workspace_root, resolved_path)))

    add_artifact_ref(state.final_artifacts_ref)
    _add_agent5_manifest_artifacts(state, add_artifact_ref)

    for artifact_ref in (
        state.build_spec_ref,
        state.migration_plan_ref,
        state.adrs_ref,
        state.architecture_diagram_ref,
        state.diagram_ref,
    ):
        add_artifact_ref(artifact_ref)

    return package_files


def _add_agent5_manifest_artifacts(
    state: MMISGlobalState,
    add_artifact_ref: Any,
) -> None:
    if not state.final_artifacts_ref:
        return
    try:
        manifest_path = _resolve_artifact_path(state, state.final_artifacts_ref)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (HTTPException, OSError, json.JSONDecodeError):
        return

    artifacts = manifest.get("artifacts") if isinstance(manifest, dict) else None
    if not isinstance(artifacts, list):
        return

    for artifact in artifacts:
        if not isinstance(artifact, dict):
            continue
        artifact_ref = artifact.get("path") or artifact.get("artifact_ref") or artifact.get("file_path")
        if isinstance(artifact_ref, str):
            add_artifact_ref(artifact_ref)


def _state_workspace_root(state: MMISGlobalState) -> Path:
    if not state.workspace_path:
        raise HTTPException(
            status_code=404,
            detail="Run workspace path is not available",
        )
    return Path(state.workspace_path).resolve()


def _zip_archive_name(workspace_root: Path, artifact_path: Path) -> str:
    output_root = workspace_root / "output"
    try:
        archive_name = artifact_path.relative_to(output_root)
    except ValueError:
        archive_name = artifact_path.relative_to(workspace_root)
    return archive_name.as_posix()


def _update_markdown_artifact_response_for_ref(
    state: MMISGlobalState,
    artifact_key: str,
    artifact_ref: str,
    content: str,
) -> PipelineArtifactResponse:
    artifact_path = _resolve_artifact_path(state, artifact_ref)
    if not artifact_path.exists() or not artifact_path.is_file():
        raise HTTPException(
            status_code=404,
            detail=f"Artifact '{artifact_key}' does not exist on disk yet",
        )

    if artifact_path.suffix.lower() not in {".md", ".markdown"}:
        raise HTTPException(
            status_code=415,
            detail=f"Artifact '{artifact_key}' is not a markdown file",
        )

    try:
        artifact_path.write_text(content, encoding="utf-8")
    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Artifact '{artifact_key}' could not be saved",
        ) from exc

    return _artifact_response_for_ref(state, artifact_key, artifact_ref)


@router.get("/{run_id}/source-snippet", response_model=SourceSnippetResponse)
def get_pipeline_source_snippet(
    run_id: str,
    file_id: str = Query(..., min_length=1),
    start_line: int = Query(1, ge=1),
    end_line: int = Query(120, ge=1),
) -> SourceSnippetResponse:
    state = _load_state_for_run(run_id)
    analysis_report = _load_analysis_report_for_state(state)
    legacy_sources = analysis_report.get("legacy_sources")

    if not isinstance(legacy_sources, list):
        raise HTTPException(
            status_code=404,
            detail="Analyse Code Agent report does not include legacy source inventory",
        )

    source_entry = next(
        (
            source
            for source in legacy_sources
            if isinstance(source, dict) and str(source.get("file_id") or "") == file_id
        ),
        None,
    )
    if not source_entry:
        raise HTTPException(
            status_code=404,
            detail=f"File id '{file_id}' was not found in Analyse Code Agent inventory",
        )

    source_root = Path(state.workspace_path or "") / "input" / "agent_1_source"
    source_path = (source_root / str(source_entry.get("file_path") or "")).resolve()
    source_root_resolved = source_root.resolve()

    if not _path_is_within(source_path, source_root_resolved):
        raise HTTPException(status_code=403, detail="Source path is outside the Analyse Code Agent source workspace")
    if not source_path.exists() or not source_path.is_file():
        raise HTTPException(status_code=404, detail=f"Source file '{file_id}' does not exist on disk")

    effective_end = min(max(end_line, start_line), start_line + 499)
    try:
        lines = source_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        raise HTTPException(status_code=422, detail=f"Unable to read source file '{file_id}'") from exc

    selected = lines[start_line - 1:effective_end]
    numbered = "\n".join(
        f"{line_number:>5} | {line}"
        for line_number, line in enumerate(selected, start=start_line)
    )

    return SourceSnippetResponse(
        file_id=file_id,
        file_path=str(source_entry.get("file_path") or file_id),
        start_line=start_line,
        end_line=min(effective_end, len(lines)),
        content=numbered or "(No lines found in the selected range.)",
    )


@router.get("/{run_id}/hitl/current", response_model=HitlCurrentResponse)
def get_current_hitl(run_id: str) -> HitlCurrentResponse:
    state = _load_state_for_run(run_id)
    _refresh_open_questions_from_artifacts(state)
    gate = current_pending_gate(state)
    if gate is None:
        latest_instruction = latest_rework_instruction(state)
        logger.info(
            "event=hitl_current run_id=%s pending=false status=%s open_questions=%s latest_rework=%s",
            state.run_id,
            state.status.value,
            _open_question_count(state),
            latest_instruction.target_agent.value if latest_instruction else None,
        )
        append_run_log(
            state,
            "hitl_current",
            log_name="hitl",
            pending=False,
            status=state.status.value,
            open_questions=_open_question_count(state),
            latest_rework=latest_instruction.target_agent.value if latest_instruction else None,
        )
        return HitlCurrentResponse(
            run_id=state.run_id,
            status=state.status.value,
            pending=False,
            latest_rework_instruction=(
                latest_instruction.model_dump(mode="json")
                if latest_instruction
                else None
            ),
            message="No global HITL gate is currently pending.",
    )

    gate_id = GateID(gate.gate_id)
    questions = _questions_for_gate(state, gate.review_phase, gate_id=gate_id)
    logger.info(
        "event=hitl_current run_id=%s pending=true gate_id=%s gate_status=%s review_phase=%s open_questions=%s artifacts=%s",
        state.run_id,
        gate.gate_id,
        gate.status.value,
        gate.review_phase.value if gate.review_phase else None,
        len(questions),
        len(review_artifacts_for_gate(state, gate_id, gate.review_phase)),
    )
    append_run_log(
        state,
        "hitl_current",
        log_name="hitl",
        pending=True,
        gate_id=gate.gate_id,
        gate_status=gate.status.value,
        review_phase=gate.review_phase.value if gate.review_phase else None,
        open_questions=len(questions),
        artifacts=len(review_artifacts_for_gate(state, gate_id, gate.review_phase)),
    )
    return HitlCurrentResponse(
        run_id=state.run_id,
        status=state.status.value,
        pending=True,
        gate_id=gate.gate_id,
        gate_status=gate.status.value,
        review_phase=gate.review_phase.value if gate.review_phase else None,
        created_at=gate.created_at,
        review_scope=[
            agent.value
            for agent in review_scope_for_gate(gate_id, gate.review_phase)
        ],
        review_artifacts=review_artifacts_for_gate(
            state,
            gate_id,
            gate.review_phase,
        ),
        allowed_decisions=[decision.value for decision in DecisionType],
        feedback_impacts=[
            impact.value
            for impact in allowed_feedback_impacts_for_gate(
                gate_id,
                gate.review_phase,
            )
        ],
        open_questions=questions,
        latest_rework_instruction=state.rework_instruction,
        message=(
            f"Gate '{gate.gate_id}' is waiting for human review. "
            "Submit a HITL decision to continue."
        ),
    )


@router.post(
    "/{run_id}/hitl/classify-feedback",
    response_model=FeedbackClassificationResponse,
)
def classify_hitl_feedback(
    run_id: str,
    request: FeedbackClassificationRequest,
) -> FeedbackClassificationResponse:
    state = _load_state_for_run(run_id)
    gate = current_pending_gate(state)
    gate_id = _to_internal_gate_id(request.gate_id) or (
        GateID(gate.gate_id) if gate is not None else GateID.HUMAN_GATEWAY
    )
    review_phase = request.review_phase or (gate.review_phase if gate else None)
    try:
        classification = classify_reviewer_feedback(
            request.feedback,
            gate_id,
            review_phase,
        )
    except ValueError as exc:
        logger.warning(
            "event=hitl_feedback_classification_failed run_id=%s gate_id=%s review_phase=%s error=%s",
            state.run_id,
            gate_id.value,
            review_phase.value if review_phase else None,
            exc,
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    logger.info(
        "event=hitl_feedback_classified run_id=%s gate_id=%s review_phase=%s suggested_decision=%s suggested_impact=%s target_agent=%s confidence=%s keywords=%s",
        state.run_id,
        gate_id.value,
        review_phase.value if review_phase else None,
        classification.suggested_decision_type.value,
        classification.suggested_feedback_impact.value,
        classification.suggested_target_agent.value,
        classification.confidence,
        classification.matched_keywords,
    )
    append_run_log(
        state,
        "hitl_feedback_classified",
        log_name="hitl",
        gate_id=gate_id.value,
        review_phase=review_phase.value if review_phase else None,
        suggested_decision=classification.suggested_decision_type.value,
        suggested_impact=classification.suggested_feedback_impact.value,
        target_agent=classification.suggested_target_agent.value,
        confidence=classification.confidence,
        keywords=classification.matched_keywords,
    )
    return FeedbackClassificationResponse(
        run_id=state.run_id,
        gate_id=gate_id.value,
        review_phase=review_phase.value if review_phase else None,
        suggested_decision_type=classification.suggested_decision_type.value,
        suggested_feedback_impact=classification.suggested_feedback_impact.value,
        suggested_target_agent=classification.suggested_target_agent.value,
        confidence=classification.confidence,
        matched_keywords=classification.matched_keywords,
        rationale=classification.rationale,
    )


@router.post(
    "/{run_id}/hitl/{gate_id}/decision",
    response_model=GateDecisionResponse,
)
def submit_hitl_decision(
    run_id: str,
    gate_id: PublicGateID,
    request: GateDecisionRequest,
) -> GateDecisionResponse:
    state = _load_state_for_run(run_id)
    internal_gate_id = _to_internal_gate_id(gate_id)
    logger.info(
        "event=hitl_decision_received run_id=%s gate_id=%s decision=%s reviewer=%s feedback_impact=%s amendments=%s open_question_answers=%s target_agent=%s",
        state.run_id,
        internal_gate_id.value,
        request.decision_type.value,
        request.reviewer,
        request.feedback_impact.value if request.feedback_impact else None,
        len(request.amendments),
        len(request.open_question_answers),
        request.target_agent.value if request.target_agent else None,
    )
    append_run_log(
        state,
        "hitl_decision_received",
        log_name="hitl",
        gate_id=internal_gate_id.value,
        decision=request.decision_type.value,
        reviewer=request.reviewer,
        feedback_impact=request.feedback_impact.value if request.feedback_impact else None,
        amendments=len(request.amendments),
        open_question_answers=len(request.open_question_answers),
        target_agent=request.target_agent.value if request.target_agent else None,
    )
    try:
        _apply_open_question_answers(state, request)
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"Open question '{exc.args[0]}' was not found",
        ) from exc
    decision = GateDecision(
        gate_id=internal_gate_id,
        decision_type=request.decision_type,
        reviewer=request.reviewer,
        feedback_impact=request.feedback_impact,
        notes=request.notes,
        amendments=request.amendments,
        target_agent=request.target_agent,
    )
    try:
        state = apply_gate_decision(state, decision)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    state_path = save_state(state)
    save_hitl_log(state)

    gate = state.gates[internal_gate_id.value]
    next_node = route_after_gate(state, internal_gate_id)
    next_action = _next_action_for_decision(state, next_node)
    resume_required = _resume_required(next_node)
    logger.info(
        "event=hitl_decision_applied run_id=%s gate_id=%s gate_status=%s pipeline_status=%s decision=%s target_agent=%s next_node=%s next_action=%s resume_required=%s answered_open_questions=%s state_path=%s",
        state.run_id,
        internal_gate_id.value,
        gate.status.value,
        state.status.value,
        gate.decision.value if gate.decision else request.decision_type.value,
        gate.target_agent.value if gate.target_agent else None,
        next_node,
        next_action,
        resume_required,
        len(request.open_question_answers),
        state_path,
    )
    append_run_log(
        state,
        "hitl_decision_applied",
        log_name="hitl",
        gate_id=internal_gate_id.value,
        gate_status=gate.status.value,
        pipeline_status=state.status.value,
        decision=gate.decision.value if gate.decision else request.decision_type.value,
        target_agent=gate.target_agent.value if gate.target_agent else None,
        next_node=next_node,
        next_action=next_action,
        resume_required=resume_required,
        answered_open_questions=len(request.open_question_answers),
        state_path=str(state_path),
    )
    return GateDecisionResponse(
        run_id=state.run_id,
        gate_id=internal_gate_id.value,
        status=gate.status.value,
        gate_status=gate.status.value,
        review_phase=gate.review_phase.value if gate.review_phase else None,
        pipeline_status=state.status.value,
        decision=gate.decision or request.decision_type.value,
        target_agent=gate.target_agent.value if gate.target_agent else None,
        next_node=next_node,
        resume_required=resume_required,
        next_action=next_action,
        message=_decision_message(next_action, next_node),
        state_path=str(state_path),
    )


@router.post("/{run_id}/resume", response_model=ResumeResponse)
async def resume_pipeline(run_id: str) -> ResumeResponse:
    request_started_at = time.perf_counter()
    state = _load_state_for_run(run_id)
    next_node = _resolve_resume_node(state)
    if _is_retryable_agent5_failure_resume(state, next_node):
        _clear_retryable_agent5_failures(state)
    if _is_retryable_agent2_validation_failure_resume(state, next_node):
        _clear_retryable_agent2_validation_failures(state)
    if _is_retryable_agent4_manifest_failure_resume(state, next_node):
        _clear_retryable_agent4_manifest_failures(state)
    logger.info(
        "event=pipeline_resume_requested run_id=%s next_node=%s status=%s gates=%s latest_rework=%s",
        state.run_id,
        next_node,
        state.status.value,
        list(state.gates.keys()),
        state.rework_instruction.get("target_agent") if state.rework_instruction else None,
    )
    append_run_log(
        state,
        "pipeline_resume_requested",
        next_node=next_node,
        status=state.status.value,
        gates=list(state.gates.keys()),
        latest_rework=state.rework_instruction.get("target_agent") if state.rework_instruction else None,
    )

    resume_lock = _acquire_resume_lock(state) if next_node != "__end__" else None
    if next_node != "__end__" and resume_lock is None:
        state_path = _state_path_for_run(state)
        logger.info(
            "event=pipeline_resume_skipped run_id=%s next_node=%s reason=run_already_active",
            state.run_id,
            next_node,
        )
        append_run_log(
            state,
            "pipeline_resume_skipped",
            next_node=next_node,
            status=state.status.value,
            reason="run_already_active",
        )
        return ResumeResponse(
            run_id=state.run_id,
            status=state.status.value,
            next_node=next_node,
            state_path=str(state_path),
            artifact_refs=_artifact_refs(state),
            errors=_active_errors_for_status(state),
        )

    if next_node != "__end__":
        try:
            state = await _run_graph_from_state(state, entry_node=next_node)
        except Exception as exc:
            logger.error(
                "event=pipeline_resume_graph_failed run_id=%s next_node=%s error_type=%s error=%s",
                state.run_id,
                next_node,
                type(exc).__name__,
                exc,
                exc_info=True,
            )
            append_run_log(
                state,
                "pipeline_resume_graph_failed",
                next_node=next_node,
                error_type=type(exc).__name__,
                error=str(exc),
            )
            state = record_error(state, exc, node_name=next_node)
        finally:
            _release_resume_lock(resume_lock)

    state_path = save_state(state)
    save_hitl_log(state)
    logger.info(
        "event=pipeline_resume_completed run_id=%s next_node=%s status=%s duration_ms=%s gates=%s artifact_refs=%s errors=%s state_path=%s",
        state.run_id,
        next_node,
        state.status.value,
        int((time.perf_counter() - request_started_at) * 1000),
        list(state.gates.keys()),
        _present_artifact_ref_keys(state),
        len(state.errors),
        state_path,
    )
    append_run_log(
        state,
        "pipeline_resume_completed",
        next_node=next_node,
        status=state.status.value,
        duration_ms=int((time.perf_counter() - request_started_at) * 1000),
        gates=list(state.gates.keys()),
        artifact_refs=_present_artifact_ref_keys(state),
        errors=len(state.errors),
        state_path=str(state_path),
    )

    return ResumeResponse(
        run_id=state.run_id,
        status=state.status.value,
        next_node=next_node,
        state_path=str(state_path),
        artifact_refs=_artifact_refs(state),
        errors=_active_errors_for_status(state),
    )


@router.get("/{run_id}/events")
async def stream_pipeline_events(
    run_id: str,
    request: Request,
) -> StreamingResponse:
    _validate_run_id(run_id)
    config = load_orchestrator_config()
    workspace_path = config.workspace_root / run_id
    state_path = workspace_path / "state.json"

    return StreamingResponse(
        _pipeline_event_stream(
            run_id=run_id,
            request=request,
            state_path=state_path,
            workspace_path=workspace_path,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _load_state_for_run(run_id: str) -> MMISGlobalState:
    state_path = _workspace_path_for_run(run_id) / "state.json"
    if not state_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"No state.json found for run_id '{run_id}'",
        )
    state = load_state(state_path)
    if _reconcile_recoverable_state(state):
        save_state(state)
    return state


def _workspace_path_for_run(run_id: str) -> Path:
    _validate_run_id(run_id)
    config = load_orchestrator_config()
    workspace_root = config.workspace_root.resolve()
    workspace_path = (workspace_root / run_id).resolve()

    if workspace_path == workspace_root or not _path_is_within(workspace_path, workspace_root):
        raise HTTPException(status_code=400, detail="Invalid run workspace path")

    return workspace_path


def _resolve_artifact_path(state: MMISGlobalState, artifact_ref: str) -> Path:
    if not state.workspace_path:
        raise HTTPException(
            status_code=404,
            detail="Run workspace path is not available for this artifact",
        )

    workspace_root = Path(state.workspace_path).resolve()
    raw_path = Path(artifact_ref)
    candidates = [raw_path] if raw_path.is_absolute() else [workspace_root / raw_path, raw_path]
    first_allowed_candidate: Optional[Path] = None

    for candidate in candidates:
        resolved_path = candidate.resolve()
        if not _path_is_within(resolved_path, workspace_root):
            continue
        if resolved_path.exists():
            return resolved_path
        first_allowed_candidate = first_allowed_candidate or resolved_path

    if first_allowed_candidate is None:
        raise HTTPException(
            status_code=403,
            detail="Artifact path is outside the run workspace",
        )

    return first_allowed_candidate


def _load_analysis_report_for_state(state: MMISGlobalState) -> dict[str, Any]:
    if not state.analysis_report_ref:
        raise HTTPException(status_code=404, detail="Analyse Code Agent analysis report is not available yet")

    report_path = _resolve_artifact_path(state, state.analysis_report_ref)
    if not report_path.exists() or not report_path.is_file():
        raise HTTPException(status_code=404, detail="Analyse Code Agent analysis report does not exist on disk yet")

    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="Analyse Code Agent analysis report is not valid JSON") from exc

    if not isinstance(report, dict):
        raise HTTPException(status_code=422, detail="Analyse Code Agent analysis report is not a JSON object")

    return report


def _path_is_within(path: Path, parent: Path) -> bool:
    return path == parent or parent in path.parents


async def _pipeline_event_stream(
    *,
    run_id: str,
    request: Request,
    state_path: Path,
    workspace_path: Path,
) -> Any:
    cursor = StreamCursor()
    idle_terminal_polls = 0

    yield _sse_event(
        {
            "id": f"stream:{run_id}:connected",
            "category": "stream",
            "source": "orchestrator",
            "level": "info",
            "title": "Live stream connected",
            "message": "Listening for orchestrator and agent output events.",
            "timestamp": None,
            "payload": {"run_id": run_id},
        },
    )

    while not await request.is_disconnected():
        emitted_count = 0
        state = _try_load_stream_state(state_path)

        if state is None:
            if not cursor.history_keys:
                yield _sse_event(
                    {
                        "id": f"stream:{run_id}:waiting",
                        "category": "stream",
                        "source": "orchestrator",
                        "level": "info",
                        "title": "Waiting for run state",
                        "message": "The backend has not created state.json yet.",
                        "timestamp": None,
                        "payload": {"run_id": run_id},
                    },
                )
                cursor.history_keys.add(f"stream:{run_id}:waiting")
            await asyncio.sleep(1)
            continue

        state = _state_with_active_node_overlay(state)

        for event in _events_from_state(state, cursor):
            emitted_count += 1
            yield _sse_event(event)

        for event in _events_from_trace_files(workspace_path, cursor):
            emitted_count += 1
            yield _sse_event(event)

        if _stream_should_close(state):
            idle_terminal_polls = (
                idle_terminal_polls + 1
                if emitted_count == 0
                else 0
            )
            if idle_terminal_polls >= 2:
                stream_title = (
                    "Live stream waiting for review"
                    if state.status == RunStatus.PENDING_REVIEW
                    else "Live stream paused"
                )
                stream_message = (
                    "Run is awaiting a human review decision."
                    if state.status == RunStatus.PENDING_REVIEW
                    else f"Run status is {state.status.value}."
                )
                yield _sse_event(
                    {
                        "id": f"stream:{run_id}:closed:{state.status.value}",
                        "category": "stream",
                        "source": "orchestrator",
                        "level": "info",
                        "title": stream_title,
                        "message": stream_message,
                        "timestamp": None,
                        "payload": {"run_id": run_id, "status": state.status.value},
                    },
                    event="stream_closed",
                )
                break
        else:
            idle_terminal_polls = 0

        if emitted_count == 0:
            yield ": keepalive\n\n"
        await asyncio.sleep(1)


def _try_load_stream_state(state_path: Path) -> MMISGlobalState | None:
    if not state_path.exists():
        return None
    try:
        return load_state(state_path)
    except Exception:
        return None


def _events_from_state(
    state: MMISGlobalState,
    cursor: StreamCursor,
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    if cursor.last_status != state.status.value:
        cursor.last_status = state.status.value
        events.append(
            {
                "id": f"status:{state.run_id}:{state.status.value}",
                "category": "status",
                "source": "orchestrator",
                "level": _level_for_status(state.status),
                "title": f"Pipeline {state.status.value}",
                "message": _status_message(state.status),
                "timestamp": None,
                "payload": {"status": state.status.value},
            },
        )

    for run_event in state.pipeline_run_history:
        key = _history_key(run_event)
        if key in cursor.history_keys:
            continue
        cursor.history_keys.add(key)
        events.append(_event_from_run_history(state.run_id, run_event))

    for ref_name, ref_value in _artifact_refs(state).items():
        if not ref_value:
            continue
        key = f"{ref_name}:{ref_value}"
        if key in cursor.artifact_refs:
            continue
        cursor.artifact_refs.add(key)
        events.append(
            {
                "id": f"artifact:{state.run_id}:{ref_name}",
                "category": "artifact",
                "source": "orchestrator",
                "level": "success",
                "title": f"{ref_name} ready",
                "message": str(ref_value),
                "timestamp": None,
                "payload": {"artifact_ref_name": ref_name, "artifact_ref": ref_value},
            },
        )

    return events


def _events_from_trace_files(
    workspace_path: Path,
    cursor: StreamCursor,
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for trace_path in _trace_file_paths(workspace_path):
        offset_key = str(trace_path)
        offset = cursor.trace_offsets.get(offset_key, 0)
        try:
            with trace_path.open("r", encoding="utf-8") as file_obj:
                file_obj.seek(offset)
                for line in file_obj:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    events.append(_event_from_trace_record(trace_path, record))
                cursor.trace_offsets[offset_key] = file_obj.tell()
        except FileNotFoundError:
            continue
    return events


def _trace_file_paths(workspace_path: Path) -> list[Path]:
    trace_roots = [
        workspace_path / "output" / "docs" / "document_code_agent" / "traces",
        workspace_path / "output" / "docs" / "business_analysis_agent" / "traces",
        workspace_path / "output" / "logs",
    ]
    paths: list[Path] = []
    for trace_root in trace_roots:
        if not trace_root.exists():
            continue
        paths.extend(sorted(trace_root.glob("*.jsonl")))
        paths.extend(sorted(trace_root.glob("*.log")))
    return paths


def _event_from_run_history(
    run_id: str,
    run_event: PipelineRunEvent,
) -> dict[str, Any]:
    display_node = _display_node(run_event.node_name)
    return {
        "id": f"history:{run_id}:{_history_key(run_event)}",
        "category": "orchestrator",
        "source": display_node,
        "level": _level_for_history_status(run_event.status),
        "title": f"{display_node} {run_event.status}",
        "message": _history_message(run_event),
        "timestamp": run_event.timestamp,
        "payload": run_event.model_dump(mode="json"),
    }


def _event_from_trace_record(
    trace_path: Path,
    record: dict[str, Any],
) -> dict[str, Any]:
    kind = str(record.get("kind") or "event")
    event_name = str(record.get("event") or record.get("name") or kind)
    timestamp = record.get("ts") or record.get("timestamp_utc")
    payload = record.get("payload") if isinstance(record.get("payload"), dict) else {}
    source = _trace_source(trace_path, record)
    title, message, level = _trace_title_message_level(kind, event_name, record, payload, source)
    event_id = (
        f"trace:{trace_path.name}:"
        f"{timestamp}:{kind}:{event_name}:{record.get('span_id', '')}"
    )
    return {
        "id": event_id,
        "category": "trace",
        "source": source,
        "level": level,
        "title": title,
        "message": message,
        "timestamp": timestamp,
        "payload": _compact_payload(
            {
                "trace_file": str(trace_path),
                "kind": kind,
                "event": event_name,
                **payload,
            },
        ),
    }


def _trace_title_message_level(
    kind: str,
    event_name: str,
    record: dict[str, Any],
    payload: dict[str, Any],
    source: str,
) -> tuple[str, str, str]:
    event_label = _display_trace_event(event_name)
    if kind == "span_start":
        return (
            f"{source} started {event_label}",
            _payload_summary(payload) or f"{source} work started.",
            "info",
        )
    if kind == "span_end":
        status = str(record.get("status") or "ok")
        level = "danger" if status == "error" else "success"
        message = (
            str(record.get("error_message"))
            if status == "error"
            else f"Completed in {record.get('duration_ms', 0)} ms."
        )
        return (f"{source} finished {event_label}", message, level)
    if event_name == "node5.write":
        artifact = str(payload.get("artifact") or "artifact")
        path = str(payload.get("path") or "")
        return (
            f"Wrote {artifact}",
            path or _payload_summary(payload) or "Artifact written.",
            "success",
        )
    if event_name == "llm.success":
        return (
            f"{source} LLM call completed",
            _payload_summary(payload) or "Model response received.",
            "success",
        )
    if event_name == "pipeline_error_marked_recoverable":
        return (
            f"{source} {_display_trace_event(event_name)}",
            str(record.get("message") or _payload_summary(payload) or "Recoverable pipeline issue recorded."),
            "warning",
        )
    if "failure" in event_name or "error" in event_name:
        return (f"{source} {event_label}", _payload_summary(payload), "danger")
    return (f"{source} {event_label}", _payload_summary(payload), "info")


def _payload_summary(payload: dict[str, Any]) -> str:
    interesting_keys = (
        "artifact",
        "path",
        "function_name",
        "input_tokens",
        "output_tokens",
        "bytes",
        "model",
        "status",
    )
    parts = [
        f"{key}={payload[key]}"
        for key in interesting_keys
        if payload.get(key) is not None
    ]
    if parts:
        return ", ".join(parts)
    return ""


def _compact_payload(payload: dict[str, Any]) -> dict[str, Any]:
    compacted: dict[str, Any] = {}
    for key, value in payload.items():
        if isinstance(value, str) and len(value) > 800:
            compacted[key] = f"{value[:800]}..."
        else:
            compacted[key] = value
    return compacted


def _trace_source(trace_path: Path, record: dict[str, Any]) -> str:
    agent_name = str(record.get("agent_name") or record.get("agent") or "")
    if agent_name:
        return _display_node(agent_name)

    file_source = trace_path.stem.lower()
    if file_source in {
        "agent_1",
        "agent_2",
        "agent_3",
        "agent_4",
        "agent_5",
        "orchestrator",
        "hitl",
    }:
        return _display_node(file_source)

    normalized_path = trace_path.as_posix().lower()
    if "business_analysis_agent" in normalized_path:
        return _display_node("business_analysis_agent")
    if "document_code_agent" in normalized_path:
        return _display_node("document_code_agent")
    if "architecture_agent" in normalized_path:
        return _display_node("architecture_agent")
    if "etl_developer_agent" in normalized_path:
        return _display_node("etl_developer_agent")
    return _display_node("orchestrator")


def _history_key(run_event: PipelineRunEvent) -> str:
    return (
        f"{run_event.timestamp}:"
        f"{run_event.node_name}:"
        f"{run_event.status}:"
        f"{run_event.trigger}"
    )


def _history_message(run_event: PipelineRunEvent) -> str:
    if run_event.status == "STARTED":
        return f"{_display_node(run_event.node_name)} started."
    if run_event.status == "COMPLETED":
        return f"{_display_node(run_event.node_name)} completed."
    if run_event.status == "PENDING_REVIEW":
        return f"{_display_node(run_event.node_name)} is waiting for review."
    if run_event.status == "FAILED":
        return f"{_display_node(run_event.node_name)} failed."
    return f"{_display_node(run_event.node_name)} reported {run_event.status}."


def _display_node(node_name: str) -> str:
    display_names = {
        "agent_1": "Analyse Code Agent",
        "agent_2": "Document Code Agent",
        "agent_3": "Business Analysis & Future-State Agent",
        "agent_4": "Architecture Agent",
        "agent_4_review": "Architecture Agent Draft Review",
        "agent_5": "ETL Developer Agent",
        "analyse_code_agent": "Analyse Code Agent",
        "document_code_agent": "Document Code Agent",
        "business_analysis_agent": "Business Analysis & Future-State Agent",
        "architecture_agent": "Architecture Agent",
        "etl_developer_agent": "ETL Developer Agent",
        "human_gateway": "Human Gateway",
        "macro_review_gateway": "Macro Review Gateway",
        "orchestrator": "Orchestrator",
        "hitl": "Orchestrator",
    }
    return display_names.get(node_name, node_name.replace("_", " ").title())


def _display_trace_event(event_name: str) -> str:
    labels = {
        "node1.input_validation": "input validation",
        "node2a.tech_deterministic": "technical deterministic pass",
        "node2a.execution_order": "execution order section",
        "node2a.schema_definitions": "schema definitions section",
        "node2a.lineage": "lineage section",
        "node2a.low_confidence_flags": "low-confidence flags section",
        "node2a.serialised": "technical section serialization",
        "node2b.tech_llm": "technical LLM enrichment",
        "node3a.executive_summary": "executive summary",
        "node3b.func_parallel": "functional specification generation",
        "node4.cross_validation": "cross validation",
        "node4.check": "cross-validation check",
        "node4.warnings": "cross-validation warnings",
        "node4.validation_passed": "validation pass",
        "node5.versioned_output": "versioned output",
        "input_contract_normalizer": "input contract normalization",
        "planner": "execution planning",
        "business_rule_synthesizer": "business rule synthesis",
        "workload_profiler": "workload profiling",
        "pattern_classifier": "pattern classification",
        "governance_reviewer": "governance review",
        "target_option_mapper": "target option mapping",
        "sizing_cost_estimator": "sizing and cost estimation",
        "risk_redesign_register": "risk and redesign register",
        "critic_evaluator": "critic evaluation",
        "conditional_hitl_gate": "conditional HITL gate",
        "brief_synthesizer": "future-state brief synthesis",
        "future_state_brief_synthesizer": "future-state brief synthesis",
        "guardrail_schema_validator": "schema guardrail validation",
        "artifact_publisher": "artifact publishing",
        "technical_spec": "technical specification",
        "technical_spec_json": "technical specification JSON",
        "functional_spec": "functional specification",
        "functional_spec_json": "functional specification JSON",
        "metadata_sidecar": "metadata sidecar",
    }
    if event_name in labels:
        return labels[event_name]
    if event_name.startswith("llm."):
        return "LLM " + event_name.removeprefix("llm.").replace("_", " ")
    return event_name.replace(".", " ").replace("_", " ")


def _level_for_status(status: RunStatus) -> str:
    if status == RunStatus.FAILED:
        return "danger"
    if status == RunStatus.BLOCKED:
        return "warning"
    if status == RunStatus.COMPLETED:
        return "success"
    return "info"


def _level_for_history_status(status: str) -> str:
    if status == "FAILED":
        return "danger"
    if status == "COMPLETED":
        return "success"
    if status == "PENDING_REVIEW":
        return "warning"
    return "info"


def _status_message(status: RunStatus) -> str:
    if status == RunStatus.PENDING_REVIEW:
        return "The run is paused at a human review gate."
    if status == RunStatus.COMPLETED:
        return "The run has completed."
    if status == RunStatus.FAILED:
        return "The run failed."
    if status == RunStatus.BLOCKED:
        return "The run is blocked."
    return "The run is active."


def _stream_should_close(state: MMISGlobalState) -> bool:
    return state.status in {
        RunStatus.BLOCKED,
        RunStatus.COMPLETED,
        RunStatus.FAILED,
        RunStatus.PENDING_REVIEW,
    }


def _sse_event(
    payload: dict[str, Any],
    *,
    event: str = "pipeline_event",
) -> str:
    event_id = str(payload.get("id") or "")
    encoded = json.dumps(payload, default=str)
    return f"id: {event_id}\nevent: {event}\ndata: {encoded}\n\n"


def _resolve_resume_node(state: MMISGlobalState) -> str:
    pending_gates = [
        gate_id
        for gate_id, gate in state.gates.items()
        if gate.status.value == "PENDING"
    ]
    if pending_gates:
        return route_after_gate(state, pending_gates[-1])

    if state.status == RunStatus.COMPLETED:
        return "__end__"

    if _latest_implementation_review_was_approved(state):
        return "completed"

    if _agent5_final_manifest_needs_rerun(state):
        return "agent_5"

    if _agent5_completed_without_implementation_review(state):
        return "macro_review_gateway"

    if state.status == RunStatus.FAILED and any(
        _is_retryable_agent5_failure(error)
        for error in state.errors
    ):
        return "agent_5"

    if (
        state.status == RunStatus.FAILED
        and state.analysis_report_ref
        and any(_is_retryable_agent2_validation_failure(error) for error in state.errors)
    ):
        return "agent_2"

    if (
        state.status == RunStatus.FAILED
        and state.future_state_brief_ref
        and any(_is_retryable_agent4_manifest_failure(error) for error in state.errors)
    ):
        return "agent_4"

    if state.hitl_log:
        last_gate_id = state.hitl_log[-1].gate_id
        return route_after_gate(state, last_gate_id)

    return get_entry_node_for_state(state)


def _latest_implementation_review_was_approved(state: MMISGlobalState) -> bool:
    if not state.hitl_log:
        return False
    latest = state.hitl_log[-1]
    return (
        latest.gate_id == GateID.MACRO_REVIEW_GATEWAY.value
        and latest.review_phase == MacroReviewPhase.IMPLEMENTATION
        and latest.decision == DecisionType.APPROVE
    )


def _agent5_final_manifest_needs_rerun(state: MMISGlobalState) -> bool:
    if not state.final_artifacts_ref:
        return False
    try:
        manifest_path = _resolve_artifact_path(state, state.final_artifacts_ref)
    except HTTPException:
        return False
    if not manifest_path.is_file():
        return False
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(manifest, dict):
        return False
    return (
        manifest.get("agent_name") == "etl_developer_agent"
        and manifest.get("quality_gate") == "FAIL"
        and manifest.get("recommended_action") == "NEEDS_AGENT5_RERUN"
    )


def _acquire_resume_lock(state: MMISGlobalState) -> Path | None:
    lock_path = _resume_lock_path(state)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    if lock_path.exists() and not _resume_lock_is_active(lock_path):
        lock_path.unlink(missing_ok=True)

    payload = {
        "run_id": state.run_id,
        "pid": os.getpid(),
        "created_at": time.time(),
    }
    try:
        with lock_path.open("x", encoding="utf-8") as lock_file:
            json.dump(payload, lock_file, sort_keys=True)
    except FileExistsError:
        return None
    return lock_path


def _release_resume_lock(lock_path: Path | None) -> None:
    if lock_path is not None:
        lock_path.unlink(missing_ok=True)


def _resume_lock_path(state: MMISGlobalState) -> Path:
    workspace = Path(state.workspace_path or f"workspace/{state.run_id}")
    return workspace / RESUME_LOCK_FILENAME


def _state_path_for_run(state: MMISGlobalState) -> Path:
    workspace = Path(state.workspace_path or f"workspace/{state.run_id}")
    return workspace / "state.json"


def _resume_lock_is_active(lock_path: Path) -> bool:
    try:
        lock_mtime = lock_path.stat().st_mtime
    except OSError:
        return False

    if lock_mtime < API_PROCESS_STARTED_AT:
        return False

    age_seconds = max(0.0, time.time() - lock_mtime)
    if age_seconds > RESUME_LOCK_STALE_SECONDS:
        return False

    try:
        payload = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return True

    created_at = payload.get("created_at") if isinstance(payload, dict) else None
    if isinstance(created_at, (int, float)) and created_at < API_PROCESS_STARTED_AT:
        return False

    pid = payload.get("pid") if isinstance(payload, dict) else None
    if not isinstance(pid, int) or pid <= 0:
        return True

    if os.name == "nt":
        return True

    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


AGENT5_ENTRYPOINT_WIRING_ERROR = "etl_developer_agent entrypoint is not wired yet"
AGENT5_STATE_WRITE_RACE_ERROR = ".state.json.tmp"
AGENT5_WORKER_INTERRUPTED_ERROR = "Agent 5 validation worker interrupted"
AGENT5_WORKER_INTERRUPTED_SHORT_MESSAGE = (
    "Agent 5 validation worker interrupted after publishing generated artifact snapshot."
)
AGENT2_LEGACY_SCHEMA_VALIDATION_ERROR = "Legacy Analysis Package failed schema validation"
AGENT4_EMPTY_MANIFEST_ERROR = "Manifest must contain at least one job"


def _reconcile_recoverable_state(state: MMISGlobalState) -> bool:
    changed = _normalize_recoverable_error_records(state)
    if _mark_stale_agent5_generation_as_interrupted(state):
        changed = True
    if _mark_interrupted_agent5_resume_without_state_start(state):
        changed = True
    if state.status == RunStatus.COMPLETED and state.errors:
        state.errors = []
        changed = True
    return changed


def _normalize_recoverable_error_records(state: MMISGlobalState) -> bool:
    changed = False
    for error in state.errors:
        if (
            getattr(error, "node_name", None) == "agent_5"
            and AGENT5_WORKER_INTERRUPTED_ERROR in str(getattr(error, "message", ""))
        ):
            if error.message != AGENT5_WORKER_INTERRUPTED_SHORT_MESSAGE:
                error.message = AGENT5_WORKER_INTERRUPTED_SHORT_MESSAGE
                changed = True
            if error.recoverable is not True:
                error.recoverable = True
                changed = True
        if _is_retryable_agent4_manifest_failure(error) and error.recoverable is not True:
            error.recoverable = True
            changed = True
    return changed


def _mark_stale_agent5_generation_as_interrupted(state: MMISGlobalState) -> bool:
    if state.status != RunStatus.GENERATING:
        return False

    latest_agent5_event = _latest_run_event_for_node(state, "agent_5")
    if latest_agent5_event is None or latest_agent5_event.status != "STARTED":
        return False

    lock_path = _resume_lock_path(state)
    if lock_path.exists():
        if _resume_lock_is_active(lock_path):
            return False
        lock_path.unlink(missing_ok=True)

    _record_agent5_interruption(state)
    return True


def _mark_interrupted_agent5_resume_without_state_start(state: MMISGlobalState) -> bool:
    if state.status != RunStatus.PENDING_REVIEW or not state.final_artifacts_ref:
        return False
    if current_pending_gate(state) is not None:
        return False

    gate = state.gates.get(GateID.MACRO_REVIEW_GATEWAY.value)
    if (
        gate is None
        or gate.status != GateStatus.PASSED
        or gate.review_phase != MacroReviewPhase.IMPLEMENTATION
    ):
        return False

    latest_agent5_event = _latest_orchestrator_node_event(state, "agent_5")
    if (
        latest_agent5_event is None
        or latest_agent5_event.get("event") != "orchestrator_node_start"
        or latest_agent5_event.get("status") != RunStatus.GENERATING.value
    ):
        return False

    gate_resolved_at = _parse_status_timestamp(gate.resolved_at)
    agent5_started_at = _parse_status_timestamp(latest_agent5_event.get("timestamp_utc"))
    if (
        gate_resolved_at is not None
        and agent5_started_at is not None
        and agent5_started_at <= gate_resolved_at
    ):
        return False

    lock_path = _resume_lock_path(state)
    if lock_path.exists():
        if _resume_lock_is_active(lock_path):
            return False
        lock_path.unlink(missing_ok=True)

    _record_agent5_interruption(state)
    return True


def _record_agent5_interruption(state: MMISGlobalState) -> None:
    message = AGENT5_WORKER_INTERRUPTED_SHORT_MESSAGE
    record_error(state, RuntimeError(message), node_name="agent_5")
    _normalize_recoverable_error_records(state)
    state.pipeline_run_history.append(
        PipelineRunEvent(
            node_name="agent_5",
            status="FAILED",
            timestamp=datetime.now(timezone.utc).isoformat(),
            trigger="orchestrator",
            details={
                "final_artifacts_ref": state.final_artifacts_ref,
                "reason": "validation_worker_interrupted",
            },
        ),
    )
    append_run_log(
        state,
        "pipeline_error_marked_recoverable",
        node_name="agent_5",
        status=state.status.value,
        message=message,
        final_artifacts_ref=state.final_artifacts_ref,
    )
    append_run_log(
        state,
        "node_failed",
        log_name="agent_5",
        agent="agent_5",
        status=state.status.value,
        message=(
            f"{message} Generated code artifacts are available; resume Agent 5 "
            "to regenerate the final validated package."
        ),
        final_artifacts_ref=state.final_artifacts_ref,
    )


def _agent5_completed_without_implementation_review(
    state: MMISGlobalState,
) -> bool:
    if (
        state.status != RunStatus.GENERATING
        or state.errors
        or not state.final_artifacts_ref
    ):
        return False

    macro_gate = state.gates.get(GateID.MACRO_REVIEW_GATEWAY.value)
    if (
        macro_gate is not None
        and macro_gate.review_phase == MacroReviewPhase.IMPLEMENTATION
    ):
        return False

    latest_agent5_event = _latest_run_event_for_node(state, "agent_5")
    return latest_agent5_event is not None and latest_agent5_event.status == "COMPLETED"


def _latest_run_event_for_node(
    state: MMISGlobalState,
    node_name: str,
) -> PipelineRunEvent | None:
    for run_event in reversed(state.pipeline_run_history):
        if run_event.node_name == node_name:
            return run_event
    return None


def _is_retryable_agent5_failure_resume(state: MMISGlobalState, next_node: str) -> bool:
    return (
        next_node == "agent_5"
        and state.status == RunStatus.FAILED
        and any(_is_retryable_agent5_failure(error) for error in state.errors)
    )


def _is_retryable_agent5_failure(error: Any) -> bool:
    if getattr(error, "node_name", None) != "agent_5":
        return False
    error_type = getattr(error, "error_type", None)
    message = str(getattr(error, "message", ""))
    return (
        error_type == "AGENT_EXECUTION_FAILED"
        and AGENT5_ENTRYPOINT_WIRING_ERROR in message
    ) or (
        error_type == "FileNotFoundError"
        and AGENT5_STATE_WRITE_RACE_ERROR in message
    ) or (
        error_type == "RuntimeError"
        and AGENT5_WORKER_INTERRUPTED_ERROR in message
    )


def _clear_retryable_agent5_failures(state: MMISGlobalState) -> None:
    state.errors = [
        error
        for error in state.errors
        if not _is_retryable_agent5_failure(error)
    ]


def _is_retryable_agent4_manifest_failure_resume(
    state: MMISGlobalState,
    next_node: str,
) -> bool:
    return (
        next_node == "agent_4"
        and state.status == RunStatus.FAILED
        and state.future_state_brief_ref
        and any(_is_retryable_agent4_manifest_failure(error) for error in state.errors)
    )


def _is_retryable_agent4_manifest_failure(error: Any) -> bool:
    if getattr(error, "node_name", None) != "agent_4":
        return False
    error_type = getattr(error, "error_type", None)
    message = str(getattr(error, "message", ""))
    return (
        error_type == "AGENT_EXECUTION_FAILED"
        and AGENT4_EMPTY_MANIFEST_ERROR in message
    )


def _clear_retryable_agent4_manifest_failures(state: MMISGlobalState) -> None:
    state.errors = [
        error
        for error in state.errors
        if not _is_retryable_agent4_manifest_failure(error)
    ]


def _is_retryable_agent2_validation_failure_resume(
    state: MMISGlobalState,
    next_node: str,
) -> bool:
    return (
        next_node == "agent_2"
        and state.status == RunStatus.FAILED
        and state.analysis_report_ref
        and any(_is_retryable_agent2_validation_failure(error) for error in state.errors)
    )


def _is_retryable_agent2_validation_failure(error: Any) -> bool:
    if getattr(error, "node_name", None) != "agent_2":
        return False
    error_type = getattr(error, "error_type", None)
    message = str(getattr(error, "message", ""))
    return (
        error_type == "AGENT_EXECUTION_FAILED"
        and AGENT2_LEGACY_SCHEMA_VALIDATION_ERROR in message
    )


def _clear_retryable_agent2_validation_failures(state: MMISGlobalState) -> None:
    state.errors = [
        error
        for error in state.errors
        if not _is_retryable_agent2_validation_failure(error)
    ]


async def _run_graph_from_state(
    state: MMISGlobalState,
    *,
    entry_node: str,
) -> MMISGlobalState:
    graph = build_orchestrator_graph(entry_node=entry_node)
    result = await graph.ainvoke(state)
    if isinstance(result, MMISGlobalState):
        return result
    return MMISGlobalState.model_validate(result)


def _refresh_open_questions_from_artifacts(state: MMISGlobalState) -> None:
    before = state.model_dump(mode="json").get("open_questions", [])
    pending_gate = current_pending_gate(state)
    refresh_open_questions_for_node(state, "agent_1")
    refresh_open_questions_for_node(state, "agent_2")
    refresh_open_questions_for_node(state, "agent_3")
    if state.build_spec_ref or (
        pending_gate is not None
        and pending_gate.gate_id == GateID.MACRO_REVIEW_GATEWAY.value
        and pending_gate.review_phase == MacroReviewPhase.ARCHITECTURE
    ):
        refresh_open_questions_for_node(state, "agent_4")
    if state.final_artifacts_ref or (
        pending_gate is not None
        and pending_gate.gate_id == GateID.MACRO_REVIEW_GATEWAY.value
        and pending_gate.review_phase == MacroReviewPhase.IMPLEMENTATION
    ):
        refresh_open_questions_for_node(state, "agent_5")
    after = state.model_dump(mode="json").get("open_questions", [])
    if after != before:
        save_state(state)


def _status_response(state: MMISGlobalState) -> PipelineStatusResponse:
    state = _state_with_active_node_overlay(state)
    state_dump = state.model_dump(mode="json")
    active_errors = _active_errors_for_status(state)
    state_dump["errors"] = active_errors
    target_config = state_dump.get("target_config")
    if isinstance(target_config, dict):
        redact_source_credentials(target_config)
    return PipelineStatusResponse(
        run_id=state.run_id,
        thread_id=state.thread_id,
        status=state.status.value,
        mode=state.mode.value,
        entry_agent=state.entry_agent.value,
        stop_after_agent=(
            state.stop_after_agent.value if state.stop_after_agent else None
        ),
        workspace_path=state.workspace_path,
        gates=state_dump["gates"],
        errors=active_errors,
        artifact_refs=_artifact_refs(state),
        state=state_dump,
    )


def _active_errors_for_status(state: MMISGlobalState) -> list[dict[str, Any]]:
    state_dump = state.model_dump(mode="json")
    errors = state_dump.get("errors", [])
    if not errors:
        return []
    if state.status == RunStatus.COMPLETED:
        return []

    return [
        error
        for error in errors
        if not _error_was_recovered_by_later_node_event(error, state)
    ]


def _error_was_recovered_by_later_node_event(
    error: dict[str, Any],
    state: MMISGlobalState,
) -> bool:
    node_name = error.get("node_name")
    error_timestamp = _parse_status_timestamp(error.get("timestamp"))
    if not node_name or error_timestamp is None:
        return False

    recovery_statuses = {"STARTED", "PENDING_REVIEW", "COMPLETED", "AUTO_APPROVED"}
    for event in state.pipeline_run_history:
        if event.node_name != node_name or event.status not in recovery_statuses:
            continue
        event_timestamp = _parse_status_timestamp(event.timestamp)
        if event_timestamp is not None and event_timestamp > error_timestamp:
            return True
    return False


def _parse_status_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def _state_with_active_node_overlay(state: MMISGlobalState) -> MMISGlobalState:
    agent5_start = _latest_orchestrator_node_event(state, "agent_5")
    if (
        agent5_start is None
        or agent5_start.get("event") != "orchestrator_node_start"
        or agent5_start.get("status") != RunStatus.GENERATING.value
    ):
        return state

    lock_path = _resume_lock_path(state)
    if not lock_path.exists() or not _resume_lock_is_active(lock_path):
        return state

    updated = state.model_copy(deep=True)
    updated.status = RunStatus.GENERATING
    latest_agent5_event = _latest_run_event_for_node(updated, "agent_5")
    start_timestamp = str(agent5_start.get("timestamp_utc") or datetime.now(timezone.utc).isoformat())

    if latest_agent5_event is None or latest_agent5_event.status != "STARTED":
        updated.pipeline_run_history.append(
            PipelineRunEvent(
                node_name="agent_5",
                status="STARTED",
                timestamp=start_timestamp,
                trigger="orchestrator",
                details={
                    "source": "active_resume_overlay",
                },
            ),
        )

    return updated


def _latest_orchestrator_node_event(
    state: MMISGlobalState,
    node_name: str,
) -> dict[str, Any] | None:
    workspace = Path(state.workspace_path or f"workspace/{state.run_id}")
    log_path = workspace / "output" / "logs" / "orchestrator.log"
    if not log_path.exists():
        return None

    latest_event: dict[str, Any] | None = None
    try:
        lines = log_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None

    for line in lines:
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue

        if not isinstance(payload, dict) or payload.get("node") != node_name:
            continue

        event_name = payload.get("event")
        if event_name not in {
            "orchestrator_node_start",
            "orchestrator_node_completed",
            "orchestrator_node_failed",
            "orchestrator_node_pending_review",
        }:
            continue

        latest_event = payload

    return latest_event


def _questions_for_gate(
    state: MMISGlobalState,
    review_phase: MacroReviewPhase | None,
    gate_id: GateID | None = None,
) -> list[OpenQuestionRecord]:
    if (
        gate_id == GateID.MACRO_REVIEW_GATEWAY
        and review_phase == MacroReviewPhase.IMPLEMENTATION
    ):
        return []

    if gate_id == GateID.AGENT_4_REVIEW:
        return [
            question
            for question in state.open_questions
            if (
                question.status == OpenQuestionStatus.OPEN
                and _is_agent4_draft_review_question(question)
            )
        ]

    if review_phase is None:
        return [
            question
            for question in state.open_questions
            if question.status == OpenQuestionStatus.OPEN
        ]
    return [
        question
        for question in state.open_questions
        if (
            question.status == OpenQuestionStatus.OPEN
            and question.review_phase == review_phase
        )
    ]


def _is_agent4_draft_review_question(question: OpenQuestionRecord) -> bool:
    return (
        question.source_agent == AgentName.AGENT_4
        and bool(question.section)
        and question.section.startswith("agent_4_review.")
    )


def _apply_open_question_answers(
    state: MMISGlobalState,
    request: GateDecisionRequest,
) -> None:
    for answer in request.open_question_answers:
        answer_open_question(
            state,
            question_id=answer.question_id,
            reviewer=request.reviewer,
            answer=answer.answer,
            status=answer.status,
            notes=answer.notes,
        )


def _artifact_refs(state: MMISGlobalState) -> dict[str, Optional[str]]:
    return {
        "manifest_ref": state.manifest_ref,
        "analysis_report_ref": state.analysis_report_ref,
        "analysis_markdown_ref": state.analysis_markdown_ref,
        "technical_spec_ref": state.technical_spec_ref,
        "functional_spec_ref": state.functional_spec_ref,
        "metadata_sidecar_ref": state.metadata_sidecar_ref,
        "future_state_brief_ref": state.future_state_brief_ref,
        "adrs_ref": state.adrs_ref,
        "architecture_diagram_ref": state.architecture_diagram_ref,
        "diagram_ref": state.diagram_ref,
        "migration_plan_ref": state.migration_plan_ref,
        "build_spec_ref": state.build_spec_ref,
        "final_artifacts_ref": state.final_artifacts_ref,
        "tech_function_spec_ref": state.tech_function_spec_ref,
    }


def _present_artifact_ref_keys(state: MMISGlobalState) -> list[str]:
    return [key for key, value in _artifact_refs(state).items() if value]


def _open_question_count(state: MMISGlobalState) -> int:
    return sum(
        1
        for question in state.open_questions
        if question.status == OpenQuestionStatus.OPEN
    )

def _to_internal_gate_id(gate_id: PublicGateID | None) -> GateID | None:
    if gate_id is None:
        return None
    return GateID(gate_id.value)


def _validate_run_id(run_id: str) -> None:
    if not run_id or Path(run_id).name != run_id or run_id in {".", ".."}:
        raise HTTPException(status_code=400, detail="Invalid run_id")


def _resume_required(next_node: str) -> bool:
    return next_node not in {"__end__", "failed"}


def _next_action_for_decision(state: MMISGlobalState, next_node: str) -> str:
    if next_node == "__end__":
        if state.status.value == "BLOCKED":
            return "blocked"
        return "wait_for_review"
    if next_node == "failed":
        return "failed"
    return "call_resume"


def _decision_message(next_action: str, next_node: str) -> str:
    if next_action == "call_resume":
        return f"Decision accepted. Call /pipeline/{{run_id}}/resume to continue at {next_node}."
    if next_action == "blocked":
        return "Decision accepted. The run is blocked until escalation is resolved."
    if next_action == "failed":
        return "Decision accepted. The run has been rejected and marked failed."
    return "Decision accepted. The run is waiting for review."
