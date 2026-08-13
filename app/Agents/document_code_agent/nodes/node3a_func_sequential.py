# filename: nodes/node3a_func_sequential.py

"""Node 3a — Functional Spec sequential LLM (Executive Summary)."""
from __future__ import annotations

import json
from typing import Any

from ..config import settings
from ..llm.openai_client import get_openai_client
from ..llm.prompts import PROMPT_FUNC_EXECUTIVE_SUMMARY, SYSTEM_FUNCTIONAL
from ..nodes.llm_payloads import (
    compact_business_rules,
    compact_semantic_findings,
    compact_technical_spec_draft,
)
from ..observability.tracer import get_tracer
from ..schemas.functional_spec import ExecutiveSummary
from ..schemas.migration_context import AgentPhaseStatus, MigrationContextState


def _dump(obj: Any) -> str:
    return json.dumps(obj, default=str, indent=2)


def node3a_func_sequential(state: MigrationContextState) -> MigrationContextState:
    tracer = get_tracer(run_id=state.run_id, pipeline_id=state.pipeline_id)
    state.agent_phase_status = AgentPhaseStatus.BUILDING_FUNC_SPEC

    with tracer.span("node3a.executive_summary"):
        client = get_openai_client()
        prompt = PROMPT_FUNC_EXECUTIVE_SUMMARY.format(
            pipeline_id=state.pipeline_id,
            technical_spec_draft_json=_dump(compact_technical_spec_draft(state)),
            semantic_findings_json=_dump(compact_semantic_findings(state)),
            business_rules_json=_dump(compact_business_rules(state)),
        )
        raw = client.call_json(
            function_name="generate_executive_summary",
            system_prompt=SYSTEM_FUNCTIONAL,
            user_prompt=prompt,
            model=settings.openai_model_heavy,
            temperature=0.3,
        )
        summary = ExecutiveSummary(**raw)

    state.functional_spec_draft.executive_summary = summary
    state.patch_targets = [t for t in state.patch_targets if not t.startswith("node3a:")]
    state.token_usage_total = get_openai_client().token_meter.totals

    state.checkpoint(settings.checkpoint_dir, "node3a_done")
    return state
