from __future__ import annotations

import pytest

from app.Agents.analyse_code_agent.models.enums import ParserKey
from app.Agents.analyse_code_agent.models.ingestion import FileRecord, RoutedFile
from app.Agents.analyse_code_agent.stages.stage_3_extraction.cobol_copybook_parser import COBOLCopybookParser
from app.Agents.analyse_code_agent.stages.stage_3_extraction.cobol_parser import COBOLParser
from app.Agents.analyse_code_agent.stages.stage_3_extraction.informatica_parser import InformaticaParser
from app.Agents.analyse_code_agent.stages.stage_3_extraction.json_parser import JSONParser
from app.Agents.analyse_code_agent.stages.stage_3_extraction.properties_parser import JavaPropertiesParser
from app.Agents.analyse_code_agent.stages.stage_3_extraction.shell_parser import ShellParser
from app.Agents.analyse_code_agent.stages.stage_3_extraction.sql_parser import SQLParser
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
        routing_reason="unit test",
    )


@pytest.mark.asyncio
async def test_sql_parser_extracts_sources_filters_and_targets(tmp_path) -> None:
    path = tmp_path / "load.sql"
    path.write_text(
        "insert into tgt.orders select * from src.orders where amount > 0",
        encoding="utf-8",
    )

    rows = await SQLParser().parse(_routed(path, ParserKey.SQL, "SQL"))

    assert {"source", "target", "transformation"}.issubset({row["element_type"] for row in rows})
    assert all(row["evidence_source"] for row in rows)


@pytest.mark.asyncio
async def test_informatica_parser_extracts_powermart_core_artifacts(tmp_path) -> None:
    path = tmp_path / "mapping.xml"
    path.write_text(
        """<?xml version="1.0"?><POWERMART><REPOSITORY NAME="repo"><FOLDER NAME="Project">
<SOURCE NAME="Customers"><SOURCEFIELD NAME="CustomerId"/></SOURCE>
<TARGET NAME="CustomerTarget"><TARGETFIELD NAME="CustomerId"/></TARGET>
<MAPPING NAME="m_customers"><TRANSFORMATION NAME="SQ_Customers" TYPE="Source Qualifier"/>
<CONNECTOR FROMINSTANCE="Customers" FROMFIELD="CustomerId" TOINSTANCE="CustomerTarget" TOFIELD="CustomerId"/>
</MAPPING></FOLDER></REPOSITORY></POWERMART>""",
        encoding="utf-8",
    )

    rows = await InformaticaParser().parse(_routed(path, ParserKey.INFORMATICA, "Informatica-XML"))

    source_types = {row["source_type"] for row in rows}
    assert "informatica_source" in source_types
    assert "informatica_target" in source_types
    assert "informatica_transformation" in source_types
    assert "informatica_connector" in source_types


@pytest.mark.asyncio
async def test_shell_json_xml_and_properties_parsers_extract_structural_details(tmp_path) -> None:
    shell_path = tmp_path / "run.sh"
    shell_path.write_text("#!/bin/bash\nsqlplus user/pass @load.sql\n", encoding="utf-8")
    json_path = tmp_path / "service.json"
    json_path.write_text('{"endpoint": "https://example.test/api"}', encoding="utf-8")
    xml_path = tmp_path / "service.xml"
    xml_path.write_text("<service><endpoint url='https://example.test'/></service>", encoding="utf-8")
    props_path = tmp_path / "app.properties"
    props_path.write_text("db.url=jdbc:postgresql://host/db\n", encoding="utf-8")

    shell_rows = await ShellParser().parse(_routed(shell_path, ParserKey.SHELL, "Shell"))
    json_rows = await JSONParser().parse(_routed(json_path, ParserKey.JSON, "JSON"))
    xml_rows = await XMLParser().parse(_routed(xml_path, ParserKey.XML, "XML"))
    props_rows = await JavaPropertiesParser().parse(
        _routed(props_path, ParserKey.JAVA_PROPERTIES, "Java-Properties"),
    )

    assert shell_rows
    assert json_rows[0]["payload"]["endpoint_like_values"][0]["path"] == "$.endpoint"
    assert xml_rows[0]["payload"]["root_tag"] == "service"
    assert props_rows[0]["payload"]["endpoint_like_values"][0]["key"] == "db.url"


@pytest.mark.asyncio
async def test_cobol_and_copybook_parsers_extract_program_and_fields(tmp_path) -> None:
    cobol_path = tmp_path / "PAYROLL.cbl"
    cobol_path.write_text(
        "IDENTIFICATION DIVISION.\nPROGRAM-ID. PAYROLL.\nDATA DIVISION.\nCOPY EMPREC.\n"
        "PROCEDURE DIVISION.\nCALL 'TAXCALC'.\nREAD PAY-FILE.\n",
        encoding="utf-8",
    )
    copybook_path = tmp_path / "EMPREC.cpy"
    copybook_path.write_text(
        "       01 EMP-REC.\n          05 EMP-ID PIC 9(9).\n          05 EMP-NAME PIC X(30).\n",
        encoding="utf-8",
    )

    cobol_rows = await COBOLParser().parse(_routed(cobol_path, ParserKey.COBOL, "COBOL"))
    copybook_rows = await COBOLCopybookParser().parse(
        _routed(copybook_path, ParserKey.COBOL_COPYBOOK, "COBOL-Copybook"),
    )

    assert {"cobol_program", "cobol_copybook_reference", "cobol_call", "cobol_file_io"}.issubset(
        {row["source_type"] for row in cobol_rows},
    )
    assert any(row["payload"].get("name") == "EMP-ID" for row in copybook_rows)
