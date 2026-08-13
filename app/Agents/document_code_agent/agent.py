# filename: agent.py

"""LangGraph wiring for Agent 2 Ã¢â‚¬â€ Document Code Agent."""
from __future__ import annotations

import json
import asyncio
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Any, Iterator

from langgraph.graph import END, StateGraph

from app.Agents.orchestrator.hitl import latest_rework_instruction
from app.mmis_global_state import MMISGlobalState

from .config import settings
from .nodes import (
    node1_validate_inputs,
    node2a_tech_deterministic,
    node2b_tech_llm,
    node3a_func_sequential,
    node3b_func_parallel,
    node4_cross_validation,
    node5_versioned_output,
)
from .observability.tracer import get_tracer, reset_tracer
from .schemas.analysis_package import AnalysisPackage
from .schemas.migration_context import MigrationContextState


_RUNTIME_DIRS_LOCK = Lock()


def _route_after_node4(state: MigrationContextState) -> str:
    """Decide where to go after cross-validation.

    - No patch targets -> proceed to Node 5
    - Tech-spec patches (node2a:* / node2b:*) -> re-enter Node 2a
    - Func-spec patches (node3a:* / node3b:*) -> re-enter Node 3a
    """
    if not state.patch_targets:
        return "node5"
    if any(t.startswith(("node2a:", "node2b:")) for t in state.patch_targets):
        return "node2a"
    if any(t.startswith(("node3a:", "node3b:")) for t in state.patch_targets):
        return "node3a"
    return "node5"


def build_graph() -> Any:
    """Build and compile the LangGraph state machine for Agent 2."""
    graph = StateGraph(MigrationContextState)

    graph.add_node("node1", node1_validate_inputs)
    graph.add_node("node2a", node2a_tech_deterministic)
    graph.add_node("node2b", node2b_tech_llm)
    graph.add_node("node3a", node3a_func_sequential)
    graph.add_node("node3b", node3b_func_parallel)
    graph.add_node("node4", node4_cross_validation)
    graph.add_node("node5", node5_versioned_output)

    graph.set_entry_point("node1")

    graph.add_edge("node1", "node2a")
    graph.add_edge("node2a", "node2b")
    graph.add_edge("node2b", "node3a")
    graph.add_edge("node3a", "node3b")
    graph.add_edge("node3b", "node4")

    graph.add_conditional_edges(
        "node4",
        _route_after_node4,
        {
            "node5": "node5",
            "node2a": "node2a",
            "node3a": "node3a",
        },
    )

    graph.add_edge("node5", END)
    return graph.compile()


# --------------------------------------------------------------------------- #
# Public entry point                                                          #
# --------------------------------------------------------------------------- #
@contextmanager
def _runtime_dirs(output_root: Path | None = None) -> Iterator[None]:
    original_dirs = (
        settings.output_dir,
        settings.checkpoint_dir,
        settings.trace_dir,
    )
    if output_root is not None:
        settings.output_dir = output_root / "artifacts"
        settings.checkpoint_dir = output_root / "checkpoints"
        settings.trace_dir = output_root / "traces"

    settings.ensure_dirs()
    reset_tracer()
    try:
        yield
    finally:
        reset_tracer()
        if output_root is not None:
            (
                settings.output_dir,
                settings.checkpoint_dir,
                settings.trace_dir,
            ) = original_dirs


def run_document_code_agent(
    analysis_package_path: str | Path,
    output_root: str | Path | None = None,
    rework_instruction: dict[str, Any] | None = None,
) -> MigrationContextState:
    """Run Agent 2 end-to-end against a Legacy Analysis Package JSON file.

    Parameters
    ----------
    analysis_package_path:
        Path to a JSON file produced by Agent 1 (legacy_analysis_report.json
        format or the canonical analysis_package contract).

    Returns
    -------
    MigrationContextState
        Final state. Inspect ``agent_phase_status`` for AWAITING_APPROVAL /
        FAILED, and ``documentation.*`` for output paths.
    """
    # Agent 2 uses module-level settings for output/checkpoint/trace dirs.
    # Serialize runs so concurrent orchestrator/API requests cannot leak paths.
    with _RUNTIME_DIRS_LOCK:
        with _runtime_dirs(Path(output_root) if output_root is not None else None):
            raw_path = Path(analysis_package_path)
            raw = json.loads(raw_path.read_text(encoding="utf-8"))
            if rework_instruction is not None:
                raw["orchestrator_rework_instruction"] = rework_instruction
            analysis_package = AnalysisPackage.from_raw_report(raw)

            state = MigrationContextState(
                pipeline_id=analysis_package.pipeline_id,
                analysis_package=analysis_package,
            )

            # Initialise the singleton tracer with this run's ids
            get_tracer(run_id=state.run_id, pipeline_id=state.pipeline_id)

            compiled = build_graph()
            final = compiled.invoke(state)

            # LangGraph may return a dict-shaped state; normalise back to Pydantic
            if isinstance(final, dict):
                final = MigrationContextState.model_validate(final)
            return final


async def run(state: MMISGlobalState) -> MMISGlobalState:
    """Orchestrator adapter for Agent 2.

    The high-level orchestrator owns status, routing, history, errors, and HITL
    gates. Agent 2 owns only its artifact references in global state.
    """

    return await asyncio.to_thread(_run_orchestrator_adapter, state)


def _run_orchestrator_adapter(state: MMISGlobalState) -> MMISGlobalState:
    if not state.analysis_report_ref:
        raise ValueError("analysis_report_ref is required for Agent 2")
    if not state.workspace_path:
        raise ValueError("workspace_path is required for Agent 2")

    analysis_path = Path(state.analysis_report_ref)
    if not analysis_path.exists():
        raise FileNotFoundError(f"analysis_report_ref not found: {analysis_path}")

    output_root = Path(state.workspace_path) / "output" / "docs" / "document_code_agent"
    rework_instruction = latest_rework_instruction(state, "agent_2")
    final = run_document_code_agent(
        analysis_package_path=analysis_path,
        output_root=output_root,
        rework_instruction=(
            rework_instruction.model_dump(mode="json")
            if rework_instruction is not None
            else None
        ),
    )

    state.technical_spec_ref = final.documentation.technical_specification
    state.functional_spec_ref = final.documentation.functional_specification
    state.metadata_sidecar_ref = final.documentation.metadata_sidecar
    state.tech_function_spec_ref = final.documentation.technical_specification

    missing_refs = [
        field_name
        for field_name in (
            "technical_spec_ref",
            "functional_spec_ref",
            "metadata_sidecar_ref",
        )
        if not getattr(state, field_name)
    ]
    if missing_refs:
        raise RuntimeError(
            "Agent 2 completed without required artifact refs: "
            + ", ".join(missing_refs)
        )

    return state


run_agent = run
