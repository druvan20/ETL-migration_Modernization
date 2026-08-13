from __future__ import annotations

from app.Agents.analyse_code_agent.models.enums import ParserKey
from app.Agents.analyse_code_agent.stages.stage_1_ingestion.file_classifier import classify_files


def test_classifier_includes_legacy_and_config_files(tmp_path):
    samples = {
        "program.cbl": "IDENTIFICATION DIVISION.\nPROGRAM-ID. SAMPLE.\nPROCEDURE DIVISION.\n",
        "copybook.cpy": "       01 CUSTOMER-REC.\n          05 CUSTOMER-ID PIC 9(9).\n",
        "job.jcl": "//JOB1 JOB (ACCT),'SAMPLE'\n//STEP1 EXEC PGM=IEFBR14\n",
        "load.sas": "PROC SQL;\n  SELECT * FROM CUSTOMERS;\nQUIT;\n",
        "pipeline.yaml": "jobs:\n  build:\n    steps: []\n",
        "config.json": "{\"pipeline\": \"sample\"}\n",
        "customers.csv": "id,name\n1,Ada\n",
        "replicat.prm": "REPLICAT rep1\nMAP src.customer, TARGET tgt.customer;\n",
        "ApiClient.java": "package com.example;\npublic class ApiClient {}\n",
        "script.bteq": ".LOGON td/user,pwd;\nSELECT * FROM CUSTOMER;\n",
        "query.ddl": "CREATE TABLE CUSTOMER (ID INT);\n",
    }
    paths = []
    for name, text in samples.items():
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        paths.append(path)

    records = {path.name: record for path, record in zip(paths, classify_files(paths))}

    assert records["program.cbl"].language == "COBOL"
    assert records["program.cbl"].parser_used == ParserKey.COBOL
    assert records["copybook.cpy"].language == "COBOL-Copybook"
    assert records["copybook.cpy"].parser_used == ParserKey.COBOL_COPYBOOK
    assert records["job.jcl"].language == "JCL"
    assert records["job.jcl"].parser_used == ParserKey.LLM_ONLY
    assert records["load.sas"].language == "SAS"
    assert records["load.sas"].parser_used == ParserKey.LLM_ONLY
    assert records["pipeline.yaml"].language == "YAML"
    assert records["pipeline.yaml"].parser_used == ParserKey.LLM_ONLY
    assert records["config.json"].language == "JSON"
    assert records["config.json"].parser_used == ParserKey.JSON
    assert records["customers.csv"].language == "CSV"
    assert records["customers.csv"].parser_used == ParserKey.CSV
    assert records["replicat.prm"].language == "Oracle-GoldenGate-PRM"
    assert records["replicat.prm"].parser_used == ParserKey.GOLDENGATE_PRM
    assert records["ApiClient.java"].language == "Java"
    assert records["ApiClient.java"].parser_used == ParserKey.JAVA
    assert records["script.bteq"].language == "Teradata-BTEQ"
    assert records["script.bteq"].parser_used == ParserKey.LLM_ONLY
    assert records["query.ddl"].language == "SQL-DDL"
    assert records["query.ddl"].parser_used == ParserKey.SQL


def test_classifier_routes_generic_xml_and_properties_to_structural_parsers(tmp_path):
    xml_path = tmp_path / "service.xml"
    xml_path.write_text("<service><endpoint url=\"http://example.test\" /></service>", encoding="utf-8")
    properties_path = tmp_path / "app.properties"
    properties_path.write_text("db.url=jdbc:postgresql://host/db\nfeature.enabled=true\n", encoding="utf-8")

    records = {path.name: record for path, record in zip(
        [xml_path, properties_path],
        classify_files([xml_path, properties_path]),
    )}

    assert records["service.xml"].language == "XML"
    assert records["service.xml"].parser_used == ParserKey.XML
    assert records["app.properties"].language == "Java-Properties"
    assert records["app.properties"].parser_used == ParserKey.JAVA_PROPERTIES
