from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def sample_build_spec(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "pipeline_id": "claims_pipeline",
        "implementation_units": [
            {
                "unit_id": "claim_fact",
                "source_job_name": "legacy_claim_job",
                "outputs": ["curated.claim_fact"],
                "description": "Build claim fact pipeline.",
                "acceptance_criteria": ["Claim fact output is reconciled."],
            }
        ],
    }
    payload.update(overrides)
    return payload


def write_agent5_required_inputs(workspace: Path) -> dict[str, str]:
    docs_dir = workspace / "output" / "docs" / "architecture_agent"
    docs_dir.mkdir(parents=True, exist_ok=True)
    build_spec_ref = docs_dir / "build_spec.json"
    migration_plan_ref = docs_dir / "migration_plan.md"
    build_spec_ref.write_text(json.dumps(sample_build_spec()), encoding="utf-8")
    migration_plan_ref.write_text("# Migration Plan\n", encoding="utf-8")
    return {
        "build_spec_ref": build_spec_ref.as_posix(),
        "migration_plan_ref": migration_plan_ref.as_posix(),
    }
