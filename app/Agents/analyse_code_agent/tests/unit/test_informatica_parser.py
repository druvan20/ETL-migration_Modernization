from pathlib import Path

import pytest

from app.Agents.analyse_code_agent.models.enums import ParserKey
from app.Agents.analyse_code_agent.models.ingestion import FileRecord, IngestionManifest, RoutedFile
from app.Agents.analyse_code_agent.models.enums import SourceSystem
from app.Agents.analyse_code_agent.stages.stage_1_ingestion.file_classifier import classify_files
from app.Agents.analyse_code_agent.stages.stage_2_routing.parser_router import route_files
from app.Agents.analyse_code_agent.stages.stage_3_extraction.informatica_parser import InformaticaParser
from app.Agents.analyse_code_agent.utils.hashing import sha256_file


@pytest.fixture
def sample_informatica_file(tmp_workspace: Path) -> Path:
    f = tmp_workspace / "mapping.XML"
    f.write_text("""\
<?xml version="1.0" encoding="ISO-8859-1"?>
<!DOCTYPE POWERMART SYSTEM "powrmart.dtd">
<POWERMART>
  <REPOSITORY NAME="repo">
    <FOLDER NAME="Project">
      <SOURCE NAME="Customers" DATABASETYPE="Flat File">
        <SOURCEFIELD NAME="CustomerId" DATATYPE="number" PRECISION="8" SCALE="0"/>
      </SOURCE>
      <TARGET NAME="CustomerTarget" DATABASETYPE="Flat File">
        <TARGETFIELD NAME="CustomerId" DATATYPE="number" PRECISION="8" SCALE="0"/>
      </TARGET>
      <MAPPING NAME="m_customers">
        <TRANSFORMATION NAME="SQ_Customers" TYPE="Source Qualifier">
          <TRANSFORMFIELD NAME="CustomerId" DATATYPE="decimal" PORTTYPE="INPUT/OUTPUT"/>
        </TRANSFORMATION>
        <INSTANCE NAME="Customers" TRANSFORMATION_TYPE="Source Definition" TYPE="SOURCE"/>
        <INSTANCE NAME="CustomerTarget" TRANSFORMATION_TYPE="Target Definition" TYPE="TARGET"/>
        <CONNECTOR FROMINSTANCE="Customers" FROMINSTANCETYPE="Source Definition" FROMFIELD="CustomerId"
                   TOINSTANCE="CustomerTarget" TOINSTANCETYPE="Target Definition" TOFIELD="CustomerId"/>
      </MAPPING>
    </FOLDER>
  </REPOSITORY>
</POWERMART>
""")
    return f


def test_classifier_routes_powermart_xml_to_informatica(sample_informatica_file: Path):
    [record] = classify_files([sample_informatica_file])
    assert record.extension == ".xml"
    assert record.language == "Informatica-XML"
    assert record.parser_used == ParserKey.INFORMATICA

    manifest = IngestionManifest(
        pipeline_id="p1",
        pipeline_name="test",
        source_system=SourceSystem.INFORMATICA,
        repository_name="local",
        source_location=str(sample_informatica_file.parent),
        file_inventory=[record],
        workspace_path=sample_informatica_file.parent,
    )
    [routed] = route_files(manifest)
    assert routed.parser == ParserKey.INFORMATICA


@pytest.mark.asyncio
async def test_informatica_parser_extracts_core_artifacts(sample_informatica_file: Path):
    rf = RoutedFile(
        file=FileRecord(
            file_id="f1",
            relative_path=str(sample_informatica_file),
            absolute_path=sample_informatica_file,
            extension=".xml",
            language="Informatica-XML",
            size_bytes=sample_informatica_file.stat().st_size,
            sha256=sha256_file(sample_informatica_file),
            parser_used=ParserKey.INFORMATICA,
        ),
        parser=ParserKey.INFORMATICA,
        routing_reason="test",
    )

    extractions = await InformaticaParser().parse(rf)
    source_types = {e["source_type"] for e in extractions}
    assert "informatica_source" in source_types
    assert "informatica_target" in source_types
    assert "informatica_transformation" in source_types
    assert "informatica_mapping_flow" in source_types
    assert "informatica_connector" in source_types
    assert all(e.get("evidence_source") == "lxml_informatica_powermart" for e in extractions)
