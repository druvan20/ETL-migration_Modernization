from __future__ import annotations

from app.Agents.analyse_code_agent.graph import builder
from app.Agents.analyse_code_agent.models.ingestion import IngestionManifest
from app.Agents.analyse_code_agent.models.enums import SourceSystem


class FakeStateGraph:
    latest = None

    def __init__(self, state_type):
        self.state_type = state_type
        self.nodes = []
        self.edges = []
        self.conditional_edges = []
        FakeStateGraph.latest = self

    def add_node(self, name, func):
        self.nodes.append(name)

    def add_edge(self, start, end):
        self.edges.append((start, end))

    def add_conditional_edges(self, start, route):
        self.conditional_edges.append((start, route))

    def compile(self):
        return self


def test_graph_builds_expected_stage_wiring(monkeypatch) -> None:
    monkeypatch.setattr(builder, "StateGraph", FakeStateGraph)
    monkeypatch.setattr(builder, "START", "__start__")
    monkeypatch.setattr(builder, "END", "__end__")

    graph = builder.build_graph()

    assert graph.nodes == [
        "stage_1_ingestion",
        "stage_2_routing",
        "stage_3_extraction",
        "stage_4_semantic",
        "stage_5_graph",
        "stage_6_confidence",
        "stage_7_output",
    ]
    assert ("__start__", "stage_1_ingestion") in graph.edges
    assert ("stage_6_confidence", "stage_7_output") in graph.edges
    assert ("stage_7_output", "__end__") in graph.edges
    assert graph.conditional_edges[0][0] == "stage_1_ingestion"


def test_route_after_ingestion_halts_when_no_manifest_or_no_files() -> None:
    assert builder._route_after_ingestion({}) == builder.END

    empty_manifest = IngestionManifest(
        pipeline_id="pipe",
        pipeline_name="empty",
        source_system=SourceSystem.OTHER.value,
        repository_name="local",
        source_location="/tmp/source",
        workspace_path="/tmp/workspace",
    )

    assert builder._route_after_ingestion({"manifest": empty_manifest}) == builder.END


def test_route_after_ingestion_continues_for_files(tmp_path) -> None:
    from app.Agents.analyse_code_agent.models.enums import ParserKey
    from app.Agents.analyse_code_agent.models.ingestion import FileRecord
    from app.Agents.analyse_code_agent.utils.hashing import sha256_file

    file_path = tmp_path / "job.sql"
    file_path.write_text("select 1", encoding="utf-8")
    manifest = IngestionManifest(
        pipeline_id="pipe",
        pipeline_name="with-files",
        source_system=SourceSystem.OTHER.value,
        repository_name="local",
        source_location=str(tmp_path),
        workspace_path=tmp_path,
        file_inventory=[
            FileRecord(
                file_id="file_1",
                relative_path="job.sql",
                absolute_path=file_path,
                extension=".sql",
                language="SQL",
                size_bytes=file_path.stat().st_size,
                sha256=sha256_file(file_path),
                parser_used=ParserKey.SQL,
            ),
        ],
    )

    assert builder._route_after_ingestion({"manifest": manifest}) == "stage_2_routing"
