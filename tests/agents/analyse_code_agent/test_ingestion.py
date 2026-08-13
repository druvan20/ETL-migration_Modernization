from __future__ import annotations

import pytest

from app.Agents.analyse_code_agent.core.exceptions import IntegrityValidationError
from app.Agents.analyse_code_agent.models.enums import ParserKey
from app.Agents.analyse_code_agent.stages.stage_1_ingestion.file_classifier import classify_files
from app.Agents.analyse_code_agent.stages.stage_1_ingestion.file_discoverer import discover_files
from app.Agents.analyse_code_agent.stages.stage_1_ingestion.integrity_validator import validate_integrity
from app.Agents.analyse_code_agent.stages.stage_1_ingestion.manifest_builder import build_manifest
from app.Agents.analyse_code_agent.stages.stage_1_ingestion.source_connector import LocalConnector


@pytest.mark.asyncio
async def test_local_source_connector_copies_files_and_checksums(tmp_path) -> None:
    source = tmp_path / "source"
    workspace = tmp_path / "workspace"
    source.mkdir()
    (source / "job.sql").write_text("select * from customers", encoding="utf-8")

    result = await LocalConnector(str(source)).copy_to_workspace(workspace)

    assert (workspace / "job.sql").exists()
    assert result.source_checksums == result.workspace_checksums


@pytest.mark.asyncio
async def test_manifest_building_discovers_classifies_and_counts_files(tmp_path) -> None:
    source = tmp_path / "source"
    workspace = tmp_path / "workspace"
    source.mkdir()
    (source / "job.sql").write_text("insert into target select * from source", encoding="utf-8")
    (source / "notes.txt").write_text("not an etl file", encoding="utf-8")

    manifest = await build_manifest(
        {
            "type": "local",
            "path": str(source),
            "pipeline_id": "pipe-001",
            "pipeline_name": "Daily Load",
            "source_system": "Oracle",
        },
        workspace,
        "pipe-001",
    )

    assert manifest.pipeline_id == "pipe-001"
    assert manifest.pipeline_name == "Daily Load"
    assert manifest.file_types == {".sql": 1}
    assert manifest.file_inventory[0].parser_used == ParserKey.SQL
    assert manifest.source_readonly_confirmed is True


def test_file_discovery_respects_migrationignore(tmp_path) -> None:
    (tmp_path / ".migrationignore").write_text("ignored/*\n", encoding="utf-8")
    (tmp_path / "kept").mkdir()
    (tmp_path / "ignored").mkdir()
    (tmp_path / "kept" / "job.sql").write_text("select 1", encoding="utf-8")
    (tmp_path / "ignored" / "skip.sql").write_text("select 2", encoding="utf-8")

    discovered = {path.relative_to(tmp_path).as_posix() for path in discover_files(tmp_path)}

    assert "kept/job.sql" in discovered
    assert "ignored/skip.sql" not in discovered


def test_file_classifier_routes_legacy_and_config_files(tmp_path) -> None:
    sql = tmp_path / "load.txt"
    shell = tmp_path / "run.sh"
    inf = tmp_path / "mapping.xml"
    sql.write_text("select * from src", encoding="utf-8")
    shell.write_text("#!/bin/bash\necho run", encoding="utf-8")
    inf.write_text("<POWERMART><REPOSITORY NAME='repo'/></POWERMART>", encoding="utf-8")

    by_name = {record.absolute_path.name: record for record in classify_files([sql, shell, inf])}

    assert by_name["load.txt"].parser_used == ParserKey.SQL
    assert by_name["run.sh"].parser_used == ParserKey.SHELL
    assert by_name["mapping.xml"].parser_used == ParserKey.INFORMATICA


def test_integrity_validation_rejects_missing_or_changed_file() -> None:
    with pytest.raises(IntegrityValidationError, match="SHA256 mismatch"):
        validate_integrity({"job.sql": "source-hash"}, {"job.sql": "workspace-hash"})
