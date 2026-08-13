"""FastAPI surface for Agent 2 - Document Code Agent.

The CLI remains the simplest local entry point. This module exposes the same
runner through REST endpoints so the orchestrator, HITL UI, and downstream
agents can trigger runs and discover generated artifacts through OpenAPI.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Path as ApiPath
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .agent import run_document_code_agent
from .config import settings
from .errors import DocumentCodeAgentError
from .schemas.migration_context import MigrationContextState

_VERSION_DIR_RE = re.compile(r"^v(?P<number>\d+)$")
ArtifactName = Literal[
    "technical_spec",
    "functional_spec",
    "technical_spec_json",
    "functional_spec_json",
    "metadata_sidecar",
]
HitlAnswerStatus = Literal[
    "answered",
    "not_available",
    "not_applicable",
    "defer_to_agent3",
    "invalid",
]

app = FastAPI(
    title="Document Code Agent API",
    version=settings.agent_version,
    description=(
        "REST API for Agent 2. It generates technical and functional "
        "specifications from Agent 1 legacy analysis reports and exposes "
        "versioned artifacts for HITL and downstream agents."
    ),
)


class RunAgentRequest(BaseModel):
    """Request body for triggering Agent 2."""

    analysis_package_path: str = Field(
        ...,
        description="Absolute or process-relative path to Agent 1 legacy_analysis_report.json.",
        examples=[r"C:\Users\kolatreddy\Downloads\legacy_analysis_report 5.json"],
    )


class ArtifactPaths(BaseModel):
    """Generated artifact references."""

    technical_specification: str | None = None
    functional_specification: str | None = None
    technical_specification_json: str | None = None
    functional_specification_json: str | None = None
    metadata_sidecar: str | None = None


class AgentRunResponse(BaseModel):
    """API response returned after a completed Agent 2 run."""

    run_id: str
    pipeline_id: str
    status: str
    version: int
    artifacts: ArtifactPaths
    token_usage: dict[str, int]
    agent3_readiness: dict[str, Any] | None = None
    open_questions_count: int = 0
    metadata_summary: dict[str, Any] = Field(default_factory=dict)


class ArtifactSummaryResponse(BaseModel):
    """Artifact lookup response for an existing pipeline/version."""

    pipeline_id: str
    version: int
    artifact_dir: str
    artifacts: ArtifactPaths
    agent3_readiness: dict[str, Any] | None = None
    open_questions_count: int = 0
    metadata_summary: dict[str, Any] = Field(default_factory=dict)


class HitlAnswer(BaseModel):
    """One HITL response supplied by an SME, platform owner, or orchestrator."""

    question_id: str = Field(..., description="Question identifier emitted by Agent 2.")
    status: HitlAnswerStatus = Field(..., description="How the question was resolved.")
    answer: Any | None = Field(default=None, description="Answer value when status is answered.")
    reason: str | None = Field(default=None, description="Reason for unavailable/not-applicable/invalid status.")
    answered_by: str | None = Field(default=None, description="Human or system that supplied the answer.")


class HitlAnswersRequest(BaseModel):
    """HITL answers persisted for orchestration traceability."""

    pipeline_id: str | None = None
    version: int | None = None
    answers: list[HitlAnswer] = Field(default_factory=list)


class HitlAnswersResponse(BaseModel):
    run_id: str
    status: str
    answers_count: int
    path: str


def _absolute_or_cwd_path(raw_path: str) -> Path:
    path = Path(raw_path).expanduser()
    if path.is_absolute():
        return path
    return Path.cwd() / path


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _artifact_dir(pipeline_id: str, version: int) -> Path:
    return settings.output_dir / pipeline_id / f"v{version}"


def _latest_version_number(pipeline_id: str) -> int:
    pipeline_dir = settings.output_dir / pipeline_id
    if not pipeline_dir.exists():
        raise HTTPException(status_code=404, detail=f"No artifacts found for pipeline '{pipeline_id}'.")

    versions: list[int] = []
    for child in pipeline_dir.iterdir():
        if not child.is_dir():
            continue
        match = _VERSION_DIR_RE.match(child.name)
        if match:
            versions.append(int(match.group("number")))

    if not versions:
        raise HTTPException(status_code=404, detail=f"No version folders found for pipeline '{pipeline_id}'.")
    return max(versions)


def _artifact_paths_from_dir(artifact_dir: Path, version: int) -> ArtifactPaths:
    return ArtifactPaths(
        technical_specification=str((artifact_dir / f"technical_spec_v{version}.md").resolve()),
        functional_specification=str((artifact_dir / f"functional_spec_v{version}.md").resolve()),
        technical_specification_json=str((artifact_dir / f"technical_spec_v{version}.json").resolve()),
        functional_specification_json=str((artifact_dir / f"functional_spec_v{version}.json").resolve()),
        metadata_sidecar=str((artifact_dir / "metadata_sidecar.json").resolve()),
    )


def _artifact_file(artifact_dir: Path, version: int, artifact: ArtifactName) -> Path:
    file_name_by_artifact = {
        "technical_spec": f"technical_spec_v{version}.md",
        "functional_spec": f"functional_spec_v{version}.md",
        "technical_spec_json": f"technical_spec_v{version}.json",
        "functional_spec_json": f"functional_spec_v{version}.json",
        "metadata_sidecar": "metadata_sidecar.json",
    }
    file_path = artifact_dir / file_name_by_artifact[artifact]
    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"Artifact '{artifact}' was not found.")
    return file_path


def _metadata_summary(metadata: dict[str, Any]) -> dict[str, Any]:
    if not metadata:
        return {}
    readiness = metadata.get("agent3_readiness") or {}
    coverage = metadata.get("coverage_metrics") or {}
    return {
        "pipeline_id": metadata.get("pipeline_id"),
        "report_id": metadata.get("report_id"),
        "status": metadata.get("agent_phase_status"),
        "field_level_coverage": coverage.get("field_level_coverage"),
        "lineage_quality": readiness.get("lineage_quality"),
        "ready_for_business_analysis": readiness.get("ready_for_business_analysis"),
        "ready_for_code_generation": readiness.get("ready_for_code_generation"),
        "requires_orchestrator_approval": readiness.get("requires_orchestrator_approval"),
        "scale_profile_status": readiness.get("scale_profile_status"),
        "target_context_status": readiness.get("target_context_status"),
        "llm_backbone": metadata.get("execution_metadata", {}).get("llm_backbone"),
    }


def _metadata_path_from_state(state: MigrationContextState) -> Path | None:
    raw_path = state.documentation.metadata_sidecar
    if not raw_path:
        return None
    path = _absolute_or_cwd_path(raw_path)
    return path if path.exists() else None


def _response_from_state(state: MigrationContextState) -> AgentRunResponse:
    metadata_path = _metadata_path_from_state(state)
    metadata = _read_json(metadata_path) if metadata_path else {}
    open_questions = metadata.get("open_questions") or []

    return AgentRunResponse(
        run_id=state.run_id,
        pipeline_id=state.pipeline_id,
        status=state.agent_phase_status.value,
        version=state.documentation.version_number,
        artifacts=ArtifactPaths(
            technical_specification=str(_absolute_or_cwd_path(state.documentation.technical_specification).resolve())
            if state.documentation.technical_specification
            else None,
            functional_specification=str(_absolute_or_cwd_path(state.documentation.functional_specification).resolve())
            if state.documentation.functional_specification
            else None,
            technical_specification_json=str(_absolute_or_cwd_path(state.documentation.technical_specification_json).resolve())
            if state.documentation.technical_specification_json
            else None,
            functional_specification_json=str(_absolute_or_cwd_path(state.documentation.functional_specification_json).resolve())
            if state.documentation.functional_specification_json
            else None,
            metadata_sidecar=str(metadata_path.resolve()) if metadata_path else None,
        ),
        token_usage=state.token_usage_total,
        agent3_readiness=metadata.get("agent3_readiness"),
        open_questions_count=len(open_questions),
        metadata_summary=_metadata_summary(metadata),
    )


def _summary_for_version(pipeline_id: str, version: int) -> ArtifactSummaryResponse:
    artifact_dir = _artifact_dir(pipeline_id, version)
    if not artifact_dir.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Artifacts not found for pipeline '{pipeline_id}' version v{version}.",
        )

    metadata = _read_json(artifact_dir / "metadata_sidecar.json")
    open_questions = metadata.get("open_questions") or []
    return ArtifactSummaryResponse(
        pipeline_id=pipeline_id,
        version=version,
        artifact_dir=str(artifact_dir.resolve()),
        artifacts=_artifact_paths_from_dir(artifact_dir, version),
        agent3_readiness=metadata.get("agent3_readiness"),
        open_questions_count=len(open_questions),
        metadata_summary=_metadata_summary(metadata),
    )


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    """Simple health probe for local runs, containers, and orchestrators."""
    return {"status": "ok", "agent": settings.agent_name, "version": settings.agent_version}


@app.post("/agent2/document-code/run", response_model=AgentRunResponse, tags=["agent2"])
def run_agent2(request: RunAgentRequest) -> AgentRunResponse:
    """Run Agent 2 synchronously against an Agent 1 analysis report."""
    analysis_path = _absolute_or_cwd_path(request.analysis_package_path)
    if not analysis_path.exists():
        raise HTTPException(status_code=404, detail=f"Input file not found: {analysis_path}")

    try:
        final_state = run_document_code_agent(analysis_path)
    except DocumentCodeAgentError as exc:
        raise HTTPException(status_code=422, detail=exc.to_dict()) from exc
    except Exception as exc:  # pragma: no cover - defensive API boundary
        raise HTTPException(
            status_code=500,
            detail={"error": type(exc).__name__, "message": str(exc)},
        ) from exc

    return _response_from_state(final_state)


@app.get(
    "/agent2/document-code/pipelines/{pipeline_id}/latest",
    response_model=ArtifactSummaryResponse,
    tags=["artifacts"],
)
def get_latest_artifacts(pipeline_id: str) -> ArtifactSummaryResponse:
    """Return the latest versioned Agent 2 artifact set for a pipeline."""
    return _summary_for_version(pipeline_id, _latest_version_number(pipeline_id))


@app.get(
    "/agent2/document-code/pipelines/{pipeline_id}/versions/{version}",
    response_model=ArtifactSummaryResponse,
    tags=["artifacts"],
)
def get_versioned_artifacts(
    pipeline_id: str,
    version: int = ApiPath(..., ge=1),
) -> ArtifactSummaryResponse:
    """Return metadata and paths for a specific Agent 2 artifact version."""
    return _summary_for_version(pipeline_id, version)


@app.get(
    "/agent2/document-code/pipelines/{pipeline_id}/versions/{version}/artifacts/{artifact}",
    tags=["artifacts"],
)
def download_artifact(
    pipeline_id: str,
    artifact: ArtifactName,
    version: int = ApiPath(..., ge=1),
) -> FileResponse:
    """Download a Markdown spec, JSON spec, or metadata sidecar file."""
    artifact_dir = _artifact_dir(pipeline_id, version)
    file_path = _artifact_file(artifact_dir, version, artifact)
    return FileResponse(path=file_path, filename=file_path.name)


@app.post(
    "/agent2/document-code/runs/{run_id}/hitl-answers",
    response_model=HitlAnswersResponse,
    tags=["hitl"],
)
def record_hitl_answers(run_id: str, request: HitlAnswersRequest) -> HitlAnswersResponse:
    """Persist HITL answers for orchestrator traceability.

    This endpoint records answers; it does not automatically re-run Agent 2 or
    mutate already published spec versions.
    """
    if not request.answers:
        raise HTTPException(status_code=400, detail="At least one HITL answer is required.")

    hitl_dir = settings.output_dir.parent / "hitl_answers"
    hitl_dir.mkdir(parents=True, exist_ok=True)
    payload = request.model_dump(mode="json")
    payload.update(
        {
            "run_id": run_id,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "agent_name": settings.agent_name,
        }
    )

    answer_path = hitl_dir / f"{run_id}_hitl_answers.json"
    answer_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return HitlAnswersResponse(
        run_id=run_id,
        status="recorded",
        answers_count=len(request.answers),
        path=str(answer_path.resolve()),
    )
