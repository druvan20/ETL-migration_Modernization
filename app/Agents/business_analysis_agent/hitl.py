"""Human-in-the-loop request artifact helpers."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .artifacts import default_output_dir
from .schemas.outputs import FutureStateDesignBrief


class HITLRequestArtifact(BaseModel):
    """Persisted review request for optional human gates."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    pipeline_id: str
    required: bool
    reviewer_roles: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    open_questions_for_sme: list[str] = Field(default_factory=list)
    created_at_utc: str
    status: str = "PENDING_REVIEW"


def save_hitl_request(
    brief: FutureStateDesignBrief,
    *,
    output_dir: str | Path | None = None,
) -> str | None:
    """Save a review-request JSON only when HITL is required."""

    if not brief.hitl_gate.required:
        return None
    out_dir = Path(output_dir) if output_dir is not None else default_output_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    run_id = _safe_stem(brief.provenance.run_id)
    request = HITLRequestArtifact(
        run_id=brief.provenance.run_id,
        pipeline_id=brief.provenance.source_pipeline_id,
        required=True,
        reviewer_roles=brief.hitl_gate.reviewer_roles,
        reasons=brief.hitl_gate.reasons,
        open_questions_for_sme=brief.open_questions_for_sme,
        created_at_utc=datetime.now(UTC).isoformat(),
    )
    path = out_dir / f"{run_id}_hitl_request.json"
    path.write_text(request.model_dump_json(indent=2), encoding="utf-8")
    return str(path)


def _safe_stem(value: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", value.strip())
    return stem or "hitl_request"

