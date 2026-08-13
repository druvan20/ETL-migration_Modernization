"""Quality checks for persisted Agent 4 output directories."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


FALSE_MISSING_PATTERNS = (
    "No structured traceability records were available",
    "No transformation step catalog was available",
    "No structured business-rule decisions were available",
)
REQUIRED_DIAGRAM_KEYS = {
    "architecture_overview",
    "phase_P1",
    "phase_P2",
    "phase_P3",
    "phase_P4",
}


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _line_context(path: Path, pattern: str) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [
        f"{path}:{index}: {line.strip()}"
        for index, line in enumerate(lines, start=1)
        if pattern in line
    ]


def _manifest_has_real_job_ids(manifest: dict[str, Any]) -> bool:
    for pipeline in manifest.get("pipelines", []):
        if not isinstance(pipeline, dict):
            continue
        for job in pipeline.get("jobs", []):
            if isinstance(job, dict):
                job_id = str(job.get("job_id") or "")
                if job_id and not job_id.startswith("manifest_job_ordinal"):
                    return True
    return False


def run_output_quality_checks(output_dir: str | Path) -> list[str]:
    """Return human-readable quality failures for an Agent 4 output directory."""
    output_path = Path(output_dir)
    failures: list[str] = []
    manifest_path = output_path / "manifest.json"
    blueprint_path = output_path / "migration_blueprint.json"
    readiness_path = output_path / "implementation_readiness_fragment.md"
    diagrams_path = output_path / "diagrams_fragment.json"
    env_path = output_path / "env_topology_fragment.md"

    if manifest_path.exists() and blueprint_path.exists():
        manifest = _read_json(manifest_path)
        blueprint_text = blueprint_path.read_text(encoding="utf-8")
        if _manifest_has_real_job_ids(manifest) and "manifest_job_ordinal" in blueprint_text:
            failures.extend(_line_context(blueprint_path, "manifest_job_ordinal"))

    if readiness_path.exists():
        for pattern in FALSE_MISSING_PATTERNS:
            failures.extend(_line_context(readiness_path, pattern))

    if diagrams_path.exists():
        diagrams = _read_json(diagrams_path)
        if not isinstance(diagrams, dict) or set(diagrams) != REQUIRED_DIAGRAM_KEYS:
            failures.append(
                f"{diagrams_path}: diagram keys must be exactly {sorted(REQUIRED_DIAGRAM_KEYS)}."
            )

    if env_path.exists():
        env_text = env_path.read_text(encoding="utf-8")
        if (
            "candidate_recommended" in env_text
            and "NOT APPROVED" not in env_text
            and "HITL_REQUIRED" not in env_text
        ):
            failures.append(
                f"{env_path}: candidate target architecture is not labeled NOT APPROVED/HITL_REQUIRED."
            )

    return failures
