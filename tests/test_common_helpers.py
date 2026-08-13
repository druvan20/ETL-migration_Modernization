from __future__ import annotations

import pytest

from tests.fixtures.global_state_factory import build_global_state
from tests.helpers.assertions import (
    assert_manifest_artifact_paths_exist,
    assert_manifest_contains,
    assert_state_ref_points_to_file,
)
from tests.helpers.fake_graph import FakeCompiledGraph
from tests.helpers.fake_llm import FakeLLM, FakeLLMResponse
from tests.helpers.filesystem import write_artifact, write_bytes, write_json, write_text


def test_fake_llm_returns_scripted_outputs_and_records_prompts() -> None:
    llm = FakeLLM("first", "second")

    assert llm.invoke("prompt-1") == "first"
    assert llm.invoke("prompt-2") == "second"
    assert llm.invoke("prompt-3") == ""
    assert llm.prompts == ["prompt-1", "prompt-2", "prompt-3"]
    assert llm.call_count == 3


@pytest.mark.asyncio
async def test_fake_llm_supports_async_and_content_wrapping() -> None:
    llm = FakeLLM("answer", wrap_content=True)

    response = await llm.ainvoke("prompt")

    assert isinstance(response, FakeLLMResponse)
    assert response.content == "answer"


def test_fake_compiled_graph_returns_result_and_tracks_calls() -> None:
    graph = FakeCompiledGraph(result={"status": "ok"})

    result = graph.invoke({"status": "input"}, config={"thread_id": "thread-1"})

    assert result == {"status": "ok"}
    assert graph.call_count == 1
    assert graph.calls[0]["state"] == {"status": "input"}
    assert graph.calls[0]["kwargs"] == {"config": {"thread_id": "thread-1"}}


@pytest.mark.asyncio
async def test_fake_compiled_graph_supports_async_and_error_path() -> None:
    graph = FakeCompiledGraph(error=RuntimeError("boom"))

    with pytest.raises(RuntimeError, match="boom"):
        await graph.ainvoke({"status": "input"})


def test_filesystem_helpers_write_common_artifact_shapes(tmp_path) -> None:
    json_path = write_json(tmp_path / "manifest" / "manifest.json", {"status": "ok"})
    text_path = write_text(tmp_path / "docs" / "readme.md", "# Readme\n")
    bytes_path = write_bytes(tmp_path / "bin" / "payload.bin", b"payload")
    artifact_path = write_artifact(tmp_path, "output/docs/report.json", {"report": True})

    assert json_path.read_text(encoding="utf-8").startswith("{\n")
    assert text_path.read_text(encoding="utf-8") == "# Readme\n"
    assert bytes_path.read_bytes() == b"payload"
    assert artifact_path.is_file()


def test_assertion_helpers_validate_state_refs_and_manifest_paths(tmp_path) -> None:
    artifact = write_text(tmp_path / "output" / "artifact.txt", "ok")
    manifest = write_json(
        tmp_path / "output" / "manifest.json",
        {
            "status": "PUBLISHED",
            "quality_gate": "PASS",
            "artifacts": [{"path": artifact.as_posix()}],
        },
    )
    state = build_global_state(final_artifacts_ref=manifest.as_posix())

    assert_state_ref_points_to_file(state, "final_artifacts_ref")
    assert_manifest_contains(manifest.as_posix(), status="PUBLISHED", quality_gate="PASS")
    assert_manifest_artifact_paths_exist(manifest.as_posix())