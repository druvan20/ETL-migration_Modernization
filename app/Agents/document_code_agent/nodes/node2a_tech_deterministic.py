# filename: nodes/node2a_tech_deterministic.py

"""Node 2a — Technical Spec Deterministic Consume/Serialise.

Seven parallel deterministic functions that translate Agent 1's pre-analysed
metadata into the Technical Spec draft sections. No AST, no LLM, no parsing.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from ..config import settings
from ..observability.tracer import get_tracer
from ..schemas.analysis_package import AnalysisPackage
from ..schemas.migration_context import AgentPhaseStatus, MigrationContextState
from ..schemas.technical_spec import (
    ColumnLineageRow,
    ExecutionOrder,
    LowConfidenceFlag,
    SchemaDefinition,
)


# --------------------------------------------------------------------------- #
# Individual deterministic tools                                              #
# --------------------------------------------------------------------------- #
def consume_schema_catalog(ap: AnalysisPackage) -> list[SchemaDefinition]:
    out: list[SchemaDefinition] = []
    for entry in ap.schema_catalog:
        out.append(
            SchemaDefinition(
                table=entry.table,
                columns=entry.columns or [],
                key_columns=entry.key_columns,
                pii_columns=entry.pii_columns,
                row_count_estimate=entry.row_count_estimate,
                row_count_peak=entry.row_count_peak,
            )
        )
    return out


def consume_column_lineage(ap: AnalysisPackage) -> list[ColumnLineageRow]:
    if ap.column_lineage:
        return [
            ColumnLineageRow(
                target_table=cl.target_table,
                target_column=cl.target_column,
                source_tables=cl.source_tables,
                source_columns=cl.source_columns,
                transformation=cl.transformation,
                via_step=cl.via_step,
            )
            for cl in ap.column_lineage
        ]

    # Fall back: synthesise table-level rows from transformation steps so the
    # downstream spec has *something* to render. Marked transformation=None.
    rows: list[ColumnLineageRow] = []
    for step in ap.transformation_metadata:
        for tgt in step.target_tables:
            for src in step.source_tables:
                rows.append(
                    ColumnLineageRow(
                        target_table=tgt,
                        target_column="*",
                        source_tables=[src],
                        source_columns=["*"],
                        transformation=step.description,
                        via_step=step.step_id,
                    )
                )
    if rows:
        return rows

    # Procedural sources such as COBOL may not expose source/target tables in
    # Agent 1, but can still provide file -> transformation evidence edges.
    # Render these as explicit fallback rows instead of failing validation.
    step_by_id = {step.step_id: step for step in ap.transformation_metadata}
    for edge in ap.table_data_lineage:
        step = step_by_id.get(edge.via_step or edge.to)
        rows.append(
            ColumnLineageRow(
                target_table=edge.to,
                target_column="*",
                source_tables=[edge.from_],
                source_columns=["*"],
                transformation=(
                    step.description
                    if step
                    else "Derived file-to-transformation lineage fallback"
                ),
                via_step=edge.via_step,
            )
        )
    return rows


def consume_execution_order(ap: AnalysisPackage) -> ExecutionOrder:
    explicit = ap.execution_metadata.topological_order
    if not explicit:
        explicit = [s.step_id for s in ap.transformation_metadata]
    return ExecutionOrder(
        order=explicit,
        parallelisable_steps=ap.execution_metadata.parallelisable_steps,
        frequency=ap.execution_metadata.frequency,
        avg_runtime_minutes=ap.execution_metadata.avg_runtime_minutes,
        sla_minutes=ap.execution_metadata.sla_minutes,
    )


def flag_low_confidence_items(ap: AnalysisPackage) -> list[LowConfidenceFlag]:
    threshold = settings.low_confidence_threshold
    flags: list[LowConfidenceFlag] = []
    for element_id, score in ap.confidence_scores.items():
        if score < threshold:
            category = (
                "rule" if element_id.startswith("br_")
                else "step" if element_id.startswith("step_")
                else "element"
            )
            flags.append(
                LowConfidenceFlag(
                    element_id=element_id,
                    score=score,
                    category=category,
                    note=f"Score {score:.2f} below threshold {threshold}",
                )
            )
    return flags


# --------------------------------------------------------------------------- #
# Orchestration                                                               #
# --------------------------------------------------------------------------- #
_TASKS: dict[str, Any] = {
    "schema_definitions": consume_schema_catalog,
    "lineage": consume_column_lineage,
    "execution_order": consume_execution_order,
    "low_confidence_flags": flag_low_confidence_items,
}


def node2a_tech_deterministic(state: MigrationContextState) -> MigrationContextState:
    tracer = get_tracer(run_id=state.run_id, pipeline_id=state.pipeline_id)
    state.agent_phase_status = AgentPhaseStatus.BUILDING_TECH_SPEC

    # Honour patch loop: if patch_targets contain "node2a:<field>", only re-run that field
    patch_fields = {
        t.split(":", 1)[1]
        for t in state.patch_targets
        if t.startswith("node2a:")
    }
    tasks_to_run = (
        {k: v for k, v in _TASKS.items() if k in patch_fields}
        if patch_fields
        else _TASKS
    )

    with tracer.span("node2a.tech_deterministic", tasks=list(tasks_to_run.keys())):
        results: dict[str, Any] = {}
        with ThreadPoolExecutor(max_workers=len(tasks_to_run)) as pool:
            future_map = {
                pool.submit(fn, state.analysis_package): name
                for name, fn in tasks_to_run.items()
            }
            for fut in as_completed(future_map):
                name = future_map[fut]
                with tracer.span(f"node2a.{name}"):
                    results[name] = fut.result()
                    tracer.event(
                        "node2a.serialised",
                        name=name,
                        record_count=(
                            len(results[name])
                            if isinstance(results[name], list)
                            else 1
                        ),
                    )

    # Merge back into the technical spec draft
    tsd = state.technical_spec_draft
    if "schema_definitions" in results:
        tsd.schema_definitions = results["schema_definitions"]
    if "lineage" in results:
        tsd.lineage = results["lineage"]
    if "execution_order" in results:
        tsd.execution_order = results["execution_order"]
    if "low_confidence_flags" in results:
        tsd.low_confidence_flags = results["low_confidence_flags"]

    state.technical_spec_draft = tsd

    # Clear consumed patch targets for this node
    state.patch_targets = [t for t in state.patch_targets if not t.startswith("node2a:")]

    state.checkpoint(settings.checkpoint_dir, "node2a_done")
    return state
