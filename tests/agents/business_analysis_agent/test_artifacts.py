from __future__ import annotations

import json
from pathlib import Path

from app.Agents.business_analysis_agent.artifacts import (
    build_architecture_handoff,
    render_future_state_brief_markdown,
    save_future_state_brief,
)


def test_save_future_state_brief_writes_json_markdown_and_handoff(tmp_path, future_state_brief) -> None:
    refs = save_future_state_brief(future_state_brief, output_dir=tmp_path)

    json_path = Path(refs.json_ref)
    markdown_path = Path(refs.markdown_ref)
    handoff_path = Path(refs.architecture_handoff_ref)

    assert json_path.exists()
    assert markdown_path.exists()
    assert handoff_path.exists()
    assert json.loads(json_path.read_text(encoding="utf-8"))["provenance"]["run_id"] == "ba-unit-brief"
    assert "Future-State Design Brief" in markdown_path.read_text(encoding="utf-8")


def test_save_future_state_brief_writes_rag_contexts_when_present(tmp_path, future_state_brief) -> None:
    refs = save_future_state_brief(
        future_state_brief,
        output_dir=tmp_path,
        retrieved_contexts={"planner": [{"doc_id": "doc-1", "title": "Pattern guide"}]},
        retrieval_diagnostics={"planner": {"returned": 1}},
    )

    assert refs.rag_contexts_ref is not None
    payload = json.loads(Path(refs.rag_contexts_ref).read_text(encoding="utf-8"))
    assert payload["retrieved_contexts"]["planner"][0]["doc_id"] == "doc-1"


def test_architecture_handoff_contains_future_state_refs(future_state_brief) -> None:
    handoff = build_architecture_handoff(
        future_state_brief,
        future_state_brief_json_ref="brief.json",
        future_state_brief_markdown_ref="brief.md",
    )

    assert handoff.future_state_brief_json_ref == "brief.json"
    assert handoff.future_state_brief_markdown_ref == "brief.md"
    assert handoff.ranked_target_options
    assert handoff.pipeline_id == future_state_brief.provenance.source_pipeline_id


def test_markdown_renderer_includes_report_sections(future_state_brief) -> None:
    markdown = render_future_state_brief_markdown(future_state_brief)

    assert "## Target Options Ranked" in markdown
    assert "## Workload Profile" in markdown
    assert "## HITL Gate" in markdown
    assert "## Critic Acceptance Criteria" in markdown
