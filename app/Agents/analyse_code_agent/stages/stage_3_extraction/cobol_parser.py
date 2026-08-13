from __future__ import annotations

import re
import uuid
from typing import Any

from app.Agents.analyse_code_agent.models.ingestion import RoutedFile
from app.Agents.analyse_code_agent.stages.stage_3_extraction.base_parser import BaseParser

_PROGRAM_RE = re.compile(r"\bPROGRAM-ID\.\s*([A-Z0-9_-]+)", re.IGNORECASE)
_CALL_RE = re.compile(r"\bCALL\s+['\"]?([A-Z0-9_-]+)['\"]?", re.IGNORECASE)
_COPY_RE = re.compile(r"\bCOPY\s+([A-Z0-9_-]+)", re.IGNORECASE)
_SELECT_RE = re.compile(r"\bSELECT\s+([A-Z0-9_-]+)\s+ASSIGN\s+TO\s+([A-Z0-9_./:-]+)", re.IGNORECASE)
_FD_RE = re.compile(r"^\s*FD\s+([A-Z0-9_-]+)", re.IGNORECASE | re.MULTILINE)
_IO_RE = re.compile(r"\b(OPEN|READ|WRITE|REWRITE|DELETE|CLOSE)\s+([A-Z0-9_-]+)", re.IGNORECASE)
_DIVISION_RE = re.compile(r"\b(IDENTIFICATION|ENVIRONMENT|DATA|PROCEDURE)\s+DIVISION\b", re.IGNORECASE)


class COBOLParser(BaseParser):
    parser_key = "cobol"

    async def parse(self, routed_file: RoutedFile) -> list[dict[str, Any]]:
        text = routed_file.file.absolute_path.read_text(encoding="utf-8", errors="ignore")
        extractions: list[dict[str, Any]] = []

        for match in _PROGRAM_RE.finditer(text):
            extractions.append(_extraction(
                routed_file,
                "cobol_program",
                "metadata",
                match,
                {"program_id": match.group(1)},
            ))

        for match in _DIVISION_RE.finditer(text):
            extractions.append(_extraction(
                routed_file,
                "cobol_division",
                "metadata",
                match,
                {"division": match.group(1).upper()},
            ))

        for match in _CALL_RE.finditer(text):
            extractions.append(_extraction(
                routed_file,
                "cobol_call",
                "dependency",
                match,
                {"program": match.group(1)},
            ))

        for match in _COPY_RE.finditer(text):
            extractions.append(_extraction(
                routed_file,
                "cobol_copybook_reference",
                "dependency",
                match,
                {"copybook": match.group(1)},
            ))

        for match in _SELECT_RE.finditer(text):
            extractions.append(_extraction(
                routed_file,
                "cobol_file_select",
                "source",
                match,
                {"logical_file": match.group(1), "assigned_to": match.group(2)},
            ))

        for match in _FD_RE.finditer(text):
            extractions.append(_extraction(
                routed_file,
                "cobol_file_description",
                "source",
                match,
                {"file": match.group(1)},
            ))

        for match in _IO_RE.finditer(text):
            operation = match.group(1).upper()
            extractions.append(_extraction(
                routed_file,
                "cobol_file_io",
                "transformation",
                match,
                {"operation": operation, "file": match.group(2)},
            ))

        return extractions


def _extraction(
    routed_file: RoutedFile,
    source_type: str,
    element_type: str,
    match: re.Match[str],
    payload: dict[str, Any],
) -> dict[str, Any]:
    line_no = _line_no(match.string, match.start())
    return {
        "extraction_id": f"cobol_{uuid.uuid4().hex[:8]}",
        "source_type": source_type,
        "file_id": routed_file.file.file_id,
        "line_start": line_no,
        "line_end": line_no,
        "element_type": element_type,
        "payload": payload,
        "evidence_source": "cobol_regex",
    }


def _line_no(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1
