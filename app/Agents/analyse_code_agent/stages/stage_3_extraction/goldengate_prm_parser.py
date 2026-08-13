from __future__ import annotations

import re
import uuid
from typing import Any

from app.Agents.analyse_code_agent.models.ingestion import RoutedFile
from app.Agents.analyse_code_agent.stages.stage_3_extraction.base_parser import BaseParser

_PROCESS_RE = re.compile(r"^\s*(EXTRACT|REPLICAT)\s+([A-Za-z0-9_.$-]+)", re.IGNORECASE | re.MULTILINE)
_TRAIL_RE = re.compile(r"^\s*(EXTTRAIL|RMTTRAIL)\s+([^\s,]+)", re.IGNORECASE | re.MULTILINE)
_DB_RE = re.compile(r"^\s*(SOURCEDB|TARGETDB|USERIDALIAS)\s+([^\s,]+)", re.IGNORECASE | re.MULTILINE)
_RMTHOST_RE = re.compile(r"^\s*RMTHOST\s+([^,\s]+)(?:,\s*MGRPORT\s+(\d+))?", re.IGNORECASE | re.MULTILINE)
_TABLE_RE = re.compile(r"^\s*TABLE\s+([^;,\s]+)", re.IGNORECASE | re.MULTILINE)
_MAP_RE = re.compile(r"^\s*MAP\s+([^,\s]+)\s*,\s*TARGET\s+([^;,\s]+)", re.IGNORECASE | re.MULTILINE)


class GoldenGatePRMParser(BaseParser):
    parser_key = "goldengate_prm"

    async def parse(self, routed_file: RoutedFile) -> list[dict[str, Any]]:
        text = routed_file.file.absolute_path.read_text(encoding="utf-8", errors="ignore")
        extractions: list[dict[str, Any]] = []

        for match in _PROCESS_RE.finditer(text):
            extractions.append(_extraction(
                routed_file,
                text,
                match,
                "goldengate_process",
                "metadata",
                {"process_type": match.group(1).upper(), "name": match.group(2)},
            ))

        for match in _TRAIL_RE.finditer(text):
            extractions.append(_extraction(
                routed_file,
                text,
                match,
                "goldengate_trail",
                "dependency",
                {"trail_type": match.group(1).upper(), "path": match.group(2)},
            ))

        for match in _DB_RE.finditer(text):
            extractions.append(_extraction(
                routed_file,
                text,
                match,
                "goldengate_database_ref",
                "dependency",
                {"kind": match.group(1).upper(), "value": match.group(2)},
            ))

        for match in _RMTHOST_RE.finditer(text):
            extractions.append(_extraction(
                routed_file,
                text,
                match,
                "goldengate_remote_host",
                "dependency",
                {"host": match.group(1), "manager_port": match.group(2)},
            ))

        for match in _TABLE_RE.finditer(text):
            table = _clean_table(match.group(1))
            extractions.append(_extraction(
                routed_file,
                text,
                match,
                "goldengate_table_capture",
                "source",
                {"table": table},
                sources=[table],
            ))

        for match in _MAP_RE.finditer(text):
            source = _clean_table(match.group(1))
            target = _clean_table(match.group(2))
            extractions.append(_extraction(
                routed_file,
                text,
                match,
                "goldengate_table_mapping",
                "transformation",
                {"source_table": source, "target_table": target},
                sources=[source],
                targets=[target],
            ))

        return extractions


def _clean_table(value: str) -> str:
    return value.strip().strip(";").strip('"')


def _extraction(
    routed_file: RoutedFile,
    text: str,
    match: re.Match[str],
    source_type: str,
    element_type: str,
    payload: dict[str, Any],
    sources: list[str] | None = None,
    targets: list[str] | None = None,
) -> dict[str, Any]:
    line_no = text.count("\n", 0, match.start()) + 1
    row = {
        "extraction_id": f"ogg_{uuid.uuid4().hex[:8]}",
        "source_type": source_type,
        "file_id": routed_file.file.file_id,
        "line_start": line_no,
        "line_end": line_no,
        "element_type": element_type,
        "payload": payload,
        "evidence_source": "goldengate_prm_regex",
    }
    if sources:
        row["sources"] = sources
    if targets:
        row["targets"] = targets
    return row
