"""Local runner for the Architecture Agent."""

from __future__ import annotations

import argparse
from pathlib import Path

from app.Agents.architecture_agent.logging_utils import (
    configure_logging,
    get_logger,
    log_context,
)
from app.Agents.architecture_agent.graph import build_graph
from app.Agents.architecture_agent.state import build_initial_agent4_state
from app.Agents.architecture_agent.tools.fs_tools import read_artifact, write_artifact
from app.Agents.architecture_agent.tools.llm_client import invoke_llm
from app.Agents.architecture_agent.tools.checkpointing import (
    default_checkpoint_path,
    open_sqlite_checkpointer,
)
from app.Agents.architecture_agent.tools.template_renderer import render_migration_plan
from app.mmis_global_state import MMISGlobalState

logger = get_logger().getChild("run_agent4_local")


def build_parser() -> argparse.ArgumentParser:
    """Build the Agent 4 local runner CLI parser."""
    parser = argparse.ArgumentParser(
        description="Run the Architecture Agent locally without a FastAPI endpoint."
    )
    parser.add_argument("--run-id", required=True, help="Unique MMIS run id.")
    parser.add_argument(
        "--workspace-path",
        required=True,
        help="Workspace root used for Agent 4 artifacts.",
    )
    parser.add_argument("--manifest-ref", help="Path to the Agent 0/1 JSON manifest artifact.")
    parser.add_argument("--analysis-report-ref", help="Path to the Agent 1 JSON analysis report.")
    parser.add_argument("--technical-spec-ref", help="Path to the Agent 2 JSON technical spec.")
    parser.add_argument("--functional-spec-ref", help="Path to the Agent 2 JSON functional spec.")
    parser.add_argument(
        "--tech-function-spec-ref",
        help="Fallback path to the combined Agent 2 JSON tech/function spec.",
    )
    parser.add_argument(
        "--future-state-brief-ref",
        help="Path to the Agent 3 JSON future-state brief.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"),
        help="Console log level for the local runner.",
    )
    parser.add_argument(
        "--llm-smoke",
        action="store_true",
        help="Make one real LLM call to verify Agent 4 LLM setup.",
    )
    parser.add_argument(
        "--skip-hitl",
        action="store_true",
        help="Skip local HITL prompt after writing the draft review package.",
    )
    parser.add_argument(
        "--hitl-mode",
        default="local_cli",
        choices=("local_cli", "interrupt_payload"),
        help="HITL collection mode. interrupt_payload returns a structured review payload.",
    )
    parser.add_argument(
        "--disable-checkpoint",
        action="store_true",
        help="Run the graph without the SQLite checkpointer.",
    )
    parser.add_argument(
        "--pause-before-hitl",
        action="store_true",
        help="Checkpoint and stop immediately before the HITL prompt.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume the same run_id from its SQLite checkpoint.",
    )
    parser.add_argument(
        "--disable-llm-generation",
        action="store_true",
        help="Disable the graph's LLM architecture reasoning node.",
    )
    return parser


def build_global_state(args: argparse.Namespace) -> MMISGlobalState:
    """Create MMIS global state from local runner args."""
    return MMISGlobalState(
        run_id=args.run_id,
        workspace_path=args.workspace_path,
        thread_id=f"agent_4::{args.run_id}",
        manifest_ref=args.manifest_ref,
        analysis_report_ref=args.analysis_report_ref,
        technical_spec_ref=args.technical_spec_ref,
        functional_spec_ref=args.functional_spec_ref,
        tech_function_spec_ref=args.tech_function_spec_ref,
        future_state_brief_ref=args.future_state_brief_ref,
    )


def build_template_smoke_context(initial_state: dict) -> dict:
    """Create deterministic fake fragments for template smoke rendering."""
    source_refs = {
        "manifest_ref": initial_state.get("manifest_ref") or "not provided",
        "analysis_report_ref": initial_state.get("analysis_report_ref") or "not provided",
        "technical_spec_ref": initial_state.get("technical_spec_ref") or "not provided",
        "functional_spec_ref": initial_state.get("functional_spec_ref") or "not provided",
        "tech_function_spec_ref": initial_state.get("tech_function_spec_ref") or "not provided",
        "future_state_brief_ref": initial_state.get("future_state_brief_ref") or "not provided",
    }

    return {
        "title": "Agent 4 Migration Plan Template Smoke",
        "run_id": initial_state["run_id"],
        "review_iteration": initial_state.get("review_iteration", 0),
        "executive_summary": (
            "This smoke draft proves deterministic migration plan assembly before "
            "generation nodes are implemented."
        ),
        "blueprint": initial_state.get("blueprint") or {
            "blueprint_version": "smoke",
            "phases": {
                "P1": {
                    "name": "Foundation",
                    "description": "Prepare landing zones, governance, and observability.",
                    "objectives": ["Create target workspace", "Define audit controls"],
                },
                "P2": {
                    "name": "Pipeline Migration",
                    "description": "Move selected ETL jobs into target orchestration.",
                    "objectives": ["Migrate representative jobs", "Preserve dependencies"],
                },
                "P3": {
                    "name": "Validation",
                    "description": "Compare legacy and target outputs.",
                    "objectives": ["Run reconciliation", "Review data quality results"],
                },
                "P4": {
                    "name": "Cutover",
                    "description": "Switch consumers to approved target outputs.",
                    "objectives": ["Freeze legacy changes", "Publish final handoff"],
                },
            },
        },
        "phased_plan_body_md": initial_state.get("phased_plan_body_md") or (
            "Placeholder phased plan content generated by the local runner."
        ),
        "implementation_readiness_md": initial_state.get("implementation_readiness_md")
        or "Placeholder implementation-readiness controls for template verification.",
        "env_topology_md": initial_state.get("env_topology_md") or (
            "Placeholder environment topology covering storage, compute, orchestration, "
            "and governance."
        ),
        "diagrams_mermaid": initial_state.get("diagrams_mermaid") or {
            "architecture_overview": "flowchart LR\n    Legacy[Legacy ETL] --> Target[Target Data Platform]",
        },
        "safety_md": initial_state.get("safety_md") or (
            "Placeholder rollback and validation checkpoints for template verification."
        ),
        "source_refs": source_refs,
    }


def run_agent4_local(
    global_state: MMISGlobalState,
    llm_smoke: bool = False,
    skip_hitl: bool = False,
    disable_checkpoint: bool = False,
    pause_before_hitl: bool = False,
    resume: bool = False,
    disable_llm_generation: bool = False,
    hitl_mode: str = "local_cli",
) -> dict[str, str]:
    """Run Agent 4 locally through the LangGraph workflow when inputs are provided."""
    log_extra = {"run_id": global_state.run_id, "node": "runner"}
    with log_context(run_id=global_state.run_id, node="runner"):
        logger.info("Starting local Agent 4 run.", extra=log_extra)
        initial_state = build_initial_agent4_state(global_state)
        initial_state["enable_llm_generation"] = not disable_llm_generation
        initial_state["hitl_mode"] = hitl_mode
        has_input_refs = any(
            initial_state.get(key)
            for key in (
                "manifest_ref",
                "analysis_report_ref",
                "technical_spec_ref",
                "functional_spec_ref",
                "tech_function_spec_ref",
                "future_state_brief_ref",
            )
        )
        if has_input_refs:
            logger.info("Executing Agent 4 graph.", extra=log_extra)
            checkpoint_path = default_checkpoint_path(
                global_state.run_id,
                global_state.workspace_path,
            )
            graph_config = {
                "recursion_limit": 60,
                "configurable": {
                    "thread_id": global_state.thread_id or f"agent_4::{global_state.run_id}",
                },
            }

            if disable_checkpoint:
                if pause_before_hitl or resume:
                    raise ValueError(
                        "--pause-before-hitl and --resume require checkpointing; "
                        "remove --disable-checkpoint."
                    )
                graph = build_graph(
                    global_state.run_id,
                    interrupt_before=["hitl_review"] if skip_hitl else None,
                )
                graph_input = None if resume else initial_state
                final_state = graph.invoke(graph_input, graph_config)
                checkpoint_message = "Checkpoint disabled for this run."
            else:
                with open_sqlite_checkpointer(checkpoint_path) as checkpointer:
                    graph = build_graph(
                        global_state.run_id,
                        checkpointer=checkpointer,
                        interrupt_before=["hitl_review"]
                        if pause_before_hitl or skip_hitl
                        else None,
                    )
                    graph_input = None if resume else initial_state
                    final_state = graph.invoke(graph_input, graph_config)
                checkpoint_message = f"Checkpoint: {checkpoint_path}"

            print(checkpoint_message)
            if final_state.get("hitl_interrupt_payload"):
                print("HITL review returned an interrupt payload.")
                print(f"Draft plan: {final_state['draft_plan_path']}")
                print(f"Review manifest: {final_state['draft_review_manifest_path']}")
                print("HITL interrupt payload:")
                print(final_state["hitl_interrupt_payload"])
                return dict(final_state.get("output_paths", {}))
            if pause_before_hitl or skip_hitl:
                if skip_hitl:
                    print("HITL review skipped by --skip-hitl after pre-HITL critique.")
                else:
                    print("Paused before HITL review. Re-run with --resume to continue.")
                print(f"Draft plan: {final_state['draft_plan_path']}")
                print(f"Review manifest: {final_state['draft_review_manifest_path']}")
                if final_state.get("hitl_interrupt_payload"):
                    print("HITL interrupt payload:")
                    print(final_state["hitl_interrupt_payload"])
                return dict(final_state.get("output_paths", {}))

            print(f"Initial state created for run_id={final_state['run_id']}")
            print(f"Artifact dir: {final_state['artifact_dir']}")
            print(f"Blueprint artifact: {final_state['blueprint_path']}")
            print(
                "Blueprint assignments: "
                f"{len(final_state['blueprint'].get('job_phase_assignments', []))}"
            )
            print(f"Phased plan fragment: {final_state['phased_plan_fragment_path']}")
            print(f"Environment topology fragment: {final_state['env_topology_fragment_path']}")
            print(
                "Implementation readiness fragment: "
                f"{final_state['implementation_readiness_fragment_path']}"
            )
            print(f"Diagrams fragment: {final_state['diagrams_fragment_path']}")
            print(f"Safety fragment: {final_state['safety_fragment_path']}")
            print(f"Architecture reasoning: {final_state['architecture_reasoning_path']}")
            print(f"LLM used: {final_state.get('llm_used')}")
            print(f"LLM model: {final_state.get('llm_model')}")
            print(f"LLM reasoning effort: {final_state.get('llm_reasoning_effort')}")
            if final_state.get("llm_task_configs"):
                print("LLM task configs:")
                for task_name, task_config in sorted(final_state["llm_task_configs"].items()):
                    print(
                        "  "
                        f"{task_name}: model={task_config.get('model')} "
                        f"reasoning_effort={task_config.get('reasoning_effort')}"
                    )
            print(f"Draft plan: {final_state['draft_plan_path']}")
            print(f"Review manifest: {final_state['draft_review_manifest_path']}")
            print(f"HITL decision: {final_state['hitl_decision']}")
            print(f"Build spec: {final_state['build_spec_path']}")
            print(
                "Final artifacts manifest: "
                f"{final_state['output_paths']['final_artifacts_ref']}"
            )
            print("Updated MMISGlobalState:")
            print(final_state["global_state"].model_dump_json(indent=2))
            print(
                "Loaded upstream inputs: "
                f"{len(final_state['manifest'].get('pipelines', []))} pipelines"
            )
            if llm_smoke:
                llm_response = invoke_llm(
                    "Reply with one short sentence confirming Agent 4 LLM setup works.",
                    trace_context=final_state.get("trace_context"),
                    temperature=0,
                )
                llm_smoke_preview = str(llm_response).strip().replace("\n", " ")[:180]
                print(f"LLM smoke response: {llm_smoke_preview}")
                logger.info("Completed LLM smoke call.", extra=log_extra)
            logger.info("Completed local Agent 4 graph run.", extra=log_extra)
            return dict(final_state["output_paths"])

        logger.info("No upstream input refs provided; running template smoke only.", extra=log_extra)

        smoke_artifact_path = (
            Path(initial_state["artifact_dir"]) / "agent4_smoke_artifact.json"
        )
        smoke_payload = {
            "run_id": initial_state["run_id"],
            "status": "agent_4_filesystem_smoke_ok",
        }
        write_artifact(smoke_artifact_path, smoke_payload)
        read_back_payload = read_artifact(smoke_artifact_path)
        logger.debug(
            "Completed filesystem smoke artifact write/read at %s.",
            smoke_artifact_path,
            extra=log_extra,
        )

        draft_smoke_path = Path(initial_state["artifact_dir"]) / "migration_plan_smoke.md"
        draft_smoke_md = render_migration_plan(build_template_smoke_context(initial_state))
        initial_state["migration_plan_md"] = draft_smoke_md

        write_artifact(draft_smoke_path, draft_smoke_md)
        logger.debug(
            "Completed migration plan smoke render at %s.",
            draft_smoke_path,
            extra=log_extra,
        )

        llm_smoke_preview = None
        if llm_smoke:
            llm_response = invoke_llm(
                "Reply with one short sentence confirming Agent 4 LLM setup works.",
                trace_context=initial_state.get("trace_context"),
                temperature=0,
            )
            llm_smoke_preview = str(llm_response).strip().replace("\n", " ")[:180]
            logger.info("Completed LLM smoke call.", extra=log_extra)

        print(f"Initial state created for run_id={initial_state['run_id']}")
        print(f"Artifact dir: {initial_state['artifact_dir']}")
        print(f"Smoke artifact: {smoke_artifact_path}")
        print(f"Smoke readback status: {read_back_payload['status']}")
        print(f"Migration plan smoke draft: {draft_smoke_path}")
        if llm_smoke_preview:
            print(f"LLM smoke response: {llm_smoke_preview}")
        print("No upstream input refs provided; skipped Agent 4 graph execution.")
        if skip_hitl:
            print("Agent 4 graph execution was not started because no input refs were provided.")
        logger.info("Completed local Agent 4 run.", extra=log_extra)

        return dict(initial_state["output_paths"])


def main() -> None:
    """Run the local Agent 4 workflow."""
    parser = build_parser()
    args = parser.parse_args()
    configure_logging(args.log_level)
    global_state = build_global_state(args)
    try:
        output_paths = run_agent4_local(
            global_state,
            llm_smoke=args.llm_smoke,
            skip_hitl=args.skip_hitl,
            disable_checkpoint=args.disable_checkpoint,
            pause_before_hitl=args.pause_before_hitl,
            resume=args.resume,
            disable_llm_generation=args.disable_llm_generation,
            hitl_mode=args.hitl_mode,
        )
    except (FileNotFoundError, OSError, RuntimeError, TypeError, ValueError) as exc:
        logger.error(
            "Agent 4 local runner failed: %s.",
            exc,
            extra={"run_id": getattr(args, "run_id", "-"), "node": "runner"},
        )
        logger.debug(
            "Agent 4 local runner failure details.",
            exc_info=True,
            extra={"run_id": getattr(args, "run_id", "-"), "node": "runner"},
        )
        raise SystemExit(f"Agent 4 local runner failed: {exc}") from exc

    print("Final output paths:")
    if output_paths:
        for key, value in sorted(output_paths.items()):
            print(f"  {key}: {value}")
    else:
        print("  none")


if __name__ == "__main__":
    main()
