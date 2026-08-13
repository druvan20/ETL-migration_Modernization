# filename: tests/test_rendering_null_safety.py

"""Renderer regression coverage for nullable Agent 1 values."""
from __future__ import annotations

from document_code_agent.rendering.tech_spec_renderer import _md_table, render_technical_spec
from document_code_agent.schemas.analysis_package import AnalysisPackage
from document_code_agent.schemas.migration_context import MigrationContextState
from document_code_agent.schemas.technical_spec import ColumnLineageRow, SchemaDefinition


def test_technical_renderer_handles_none_values_in_lineage_lists():
    package = AnalysisPackage(pipeline_id="nullable_pipeline")
    state = MigrationContextState(pipeline_id=package.pipeline_id, analysis_package=package)
    state.technical_spec_draft.schema_definitions = [
        SchemaDefinition(table="target_table")
    ]
    state.technical_spec_draft.lineage = [
        ColumnLineageRow(
            target_table="target_table",
            target_column="out_col",
            source_tables=["source_table"],
            source_columns=["in_col"],
            transformation=None,
            via_step=None,
        )
    ]

    markdown = render_technical_spec(state, 1)

    assert "source_table" in markdown
    assert "NoneType" not in markdown


def test_markdown_table_handles_none_cells():
    markdown = _md_table(["A", "B"], [["x", None]])  # type: ignore[list-item]

    assert "| x | _n/a_ |" in markdown
