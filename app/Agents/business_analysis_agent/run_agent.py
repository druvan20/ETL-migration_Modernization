"""CLI runner for the Business Analysis & Future-State Agent."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dotenv import load_dotenv

from .graph.workflow import run_business_analysis_state
from .schemas.loaders import load_agent_input_bundle


def main() -> None:
    load_dotenv()
    args = _parse_args()
    target_config = _load_target_config(args.target_config)

    bundle = load_agent_input_bundle(
        args.legacy_analysis_report,
        args.technical_spec,
        args.functional_spec,
        target_config=target_config,
    )
    state = run_business_analysis_state(
        bundle,
        run_id=args.run_id,
        persist_artifacts=True,
        output_dir=args.output_dir,
    )

    if state.get("errors"):
        print("Business Analysis Agent failed:")
        for error in state["errors"]:
            print(f"- {error.get('node')}: {error.get('message')}")
        raise SystemExit(1)

    refs = state.get("artifact_refs") or {}
    print("Business Analysis Agent completed.")
    print(f"LLM/RAG graph nodes executed: {len(state.get('trace', []))} trace events")
    print(f"Future-State Brief JSON: {refs.get('json_ref')}")
    print(f"Future-State Brief Markdown: {refs.get('markdown_ref')}")
    print(f"Architecture Agent Handoff: {refs.get('architecture_handoff_ref')}")
    if refs.get("rag_contexts_ref"):
        print(f"RAG Contexts: {refs.get('rag_contexts_ref')}")
    if refs.get("hitl_request_ref"):
        print(f"HITL Request: {refs.get('hitl_request_ref')}")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Business Analysis & Future-State Agent.")
    parser.add_argument("--run-id", default="ba_local_run")
    parser.add_argument(
        "--legacy-analysis-report",
        default="app/Agents/business_analysis_agent/mocks/legacy_analysis_report.json",
    )
    parser.add_argument(
        "--technical-spec",
        default="app/Agents/business_analysis_agent/mocks/technical_spec_v3.md",
    )
    parser.add_argument(
        "--functional-spec",
        default="app/Agents/business_analysis_agent/mocks/functional_spec_v3.md",
    )
    parser.add_argument(
        "--target-config",
        default='{"target_platform":"gcp","backfill_horizon_months":24}',
        help="Inline JSON object or path to a JSON file.",
    )
    parser.add_argument("--output-dir", default="app/Agents/business_analysis_agent/out")
    return parser.parse_args()


def _load_target_config(value: str) -> dict:
    candidate_path = Path(value)
    if candidate_path.exists():
        raw = candidate_path.read_text(encoding="utf-8")
    else:
        raw = value
    loaded = json.loads(raw)
    if not isinstance(loaded, dict):
        raise ValueError("target-config must be a JSON object.")
    return loaded


if __name__ == "__main__":
    main()
