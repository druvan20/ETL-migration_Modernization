from __future__ import annotations

import pytest

from app.Agents.analyse_code_agent.models.enums import ParserKey
from app.Agents.analyse_code_agent.models.ingestion import FileRecord, RoutedFile
from app.Agents.analyse_code_agent.stages.stage_3_extraction.cobol_copybook_parser import COBOLCopybookParser
from app.Agents.analyse_code_agent.stages.stage_3_extraction.cobol_parser import COBOLParser
from app.Agents.analyse_code_agent.stages.stage_3_extraction.csv_parser import CSVParser
from app.Agents.analyse_code_agent.stages.stage_3_extraction.goldengate_prm_parser import GoldenGatePRMParser
from app.Agents.analyse_code_agent.stages.stage_3_extraction.java_parser import JavaParser
from app.Agents.analyse_code_agent.stages.stage_3_extraction.json_parser import JSONParser
from app.Agents.analyse_code_agent.stages.stage_3_extraction.properties_parser import JavaPropertiesParser
from app.Agents.analyse_code_agent.stages.stage_3_extraction.xml_parser import XMLParser
from app.Agents.analyse_code_agent.utils.hashing import sha256_file


def _routed(path, parser: ParserKey, language: str) -> RoutedFile:
    return RoutedFile(
        file=FileRecord(
            file_id=f"file_{path.stem}",
            relative_path=str(path),
            absolute_path=path,
            extension=path.suffix.lower(),
            language=language,
            size_bytes=path.stat().st_size,
            sha256=sha256_file(path),
            parser_used=parser,
        ),
        parser=parser,
        routing_reason="test",
    )


@pytest.mark.asyncio
async def test_cobol_parser_extracts_program_dependencies_and_file_io(tmp_path):
    path = tmp_path / "PAYROLL.cbl"
    path.write_text(
        "IDENTIFICATION DIVISION.\n"
        "PROGRAM-ID. PAYROLL.\n"
        "DATA DIVISION.\n"
        "COPY EMPREC.\n"
        "PROCEDURE DIVISION.\n"
        "CALL 'TAXCALC'.\n"
        "READ PAY-FILE.\n",
        encoding="utf-8",
    )

    extractions = await COBOLParser().parse(_routed(path, ParserKey.COBOL, "COBOL"))
    source_types = {ex["source_type"] for ex in extractions}

    assert "cobol_program" in source_types
    assert "cobol_copybook_reference" in source_types
    assert "cobol_call" in source_types
    assert "cobol_file_io" in source_types


@pytest.mark.asyncio
async def test_copybook_parser_extracts_fields(tmp_path):
    path = tmp_path / "EMPREC.cpy"
    path.write_text(
        "       01 EMP-REC.\n"
        "          05 EMP-ID PIC 9(9).\n"
        "          05 EMP-NAME PIC X(30).\n",
        encoding="utf-8",
    )

    extractions = await COBOLCopybookParser().parse(_routed(path, ParserKey.COBOL_COPYBOOK, "COBOL-Copybook"))

    assert any(ex["source_type"] == "cobol_copybook_record" for ex in extractions)
    assert any(ex["payload"].get("name") == "EMP-ID" for ex in extractions)


@pytest.mark.asyncio
async def test_xml_json_and_properties_parsers_extract_config(tmp_path):
    xml_path = tmp_path / "service.xml"
    xml_path.write_text("<service><endpoint url=\"http://example.test\" /></service>", encoding="utf-8")
    json_path = tmp_path / "service.json"
    json_path.write_text("{\"endpoint\": \"https://example.test/api\"}", encoding="utf-8")
    properties_path = tmp_path / "app.properties"
    properties_path.write_text("db.url=jdbc:postgresql://host/db\n", encoding="utf-8")

    xml = await XMLParser().parse(_routed(xml_path, ParserKey.XML, "XML"))
    json_rows = await JSONParser().parse(_routed(json_path, ParserKey.JSON, "JSON"))
    props = await JavaPropertiesParser().parse(_routed(properties_path, ParserKey.JAVA_PROPERTIES, "Java-Properties"))

    assert xml[0]["payload"]["root_tag"] == "service"
    assert json_rows[0]["payload"]["endpoint_like_values"][0]["path"] == "$.endpoint"
    assert props[0]["payload"]["endpoint_like_values"][0]["key"] == "db.url"


@pytest.mark.asyncio
async def test_java_parser_extracts_types_methods_and_api_endpoints(tmp_path):
    path = tmp_path / "ApiInterface.java"
    path.write_text(
        "package com.example.accountbalanceui;\n"
        "import retrofit2.Call;\n"
        "import retrofit2.http.GET;\n"
        "public interface ApiInterface {\n"
        "  @GET(\"/balance/{id}\")\n"
        "  Call<String> getBalance(String id);\n"
        "}\n",
        encoding="utf-8",
    )

    extractions = await JavaParser().parse(_routed(path, ParserKey.JAVA, "Java"))
    source_types = {ex["source_type"] for ex in extractions}
    endpoint = next(ex for ex in extractions if ex["source_type"] == "java_api_endpoint")

    assert "java_package" in source_types
    assert "java_import" in source_types
    assert "java_type" in source_types
    assert "java_method" in source_types
    assert endpoint["payload"]["http_method"] == "GET"
    assert endpoint["payload"]["path"] == "/balance/{id}"


@pytest.mark.asyncio
async def test_csv_and_goldengate_parsers_extract_schema_and_mapping(tmp_path):
    csv_path = tmp_path / "customers.csv"
    csv_path.write_text("id,name,balance\n1,Ada,10.5\n2,Grace,20.0\n", encoding="utf-8")
    prm_path = tmp_path / "replicat.prm"
    prm_path.write_text(
        "REPLICAT rep1\n"
        "USERIDALIAS dw_alias\n"
        "MAP src.customer, TARGET tgt.customer;\n",
        encoding="utf-8",
    )

    csv_rows = await CSVParser().parse(_routed(csv_path, ParserKey.CSV, "CSV"))
    ogg_rows = await GoldenGatePRMParser().parse(
        _routed(prm_path, ParserKey.GOLDENGATE_PRM, "Oracle-GoldenGate-PRM")
    )
    mapping = next(ex for ex in ogg_rows if ex["source_type"] == "goldengate_table_mapping")

    assert csv_rows[0]["payload"]["table_name"] == "customers"
    assert [c["name"] for c in csv_rows[0]["payload"]["columns"]] == ["id", "name", "balance"]
    assert mapping["sources"] == ["src.customer"]
    assert mapping["targets"] == ["tgt.customer"]
