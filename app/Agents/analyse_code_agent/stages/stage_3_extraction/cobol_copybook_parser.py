from __future__ import annotations

import re
import uuid
from typing import Any

from app.Agents.analyse_code_agent.models.ingestion import RoutedFile
from app.Agents.analyse_code_agent.stages.stage_3_extraction.base_parser import BaseParser

_FIELD_RE = re.compile(
    r"^\s*(\d{2})\s+([A-Z0-9_-]+)(?:\s+PIC\s+([A-Z0-9()VXS+-]+))?",
    re.IGNORECASE | re.MULTILINE,
)
_REDEFINES_RE = re.compile(r"\b([A-Z0-9_-]+)\s+REDEFINES\s+([A-Z0-9_-]+)", re.IGNORECASE)
_OCCURS_RE = re.compile(r"\b([A-Z0-9_-]+).*?\bOCCURS\s+(\d+)", re.IGNORECASE)


class COBOLCopybookParser(BaseParser):
    parser_key = "cobol_copybook"

    async def parse(self, routed_file: RoutedFile) -> list[dict[str, Any]]:
        text = routed_file.file.absolute_path.read_text(encoding="utf-8", errors="ignore")
        fields: list[dict[str, Any]] = []
        extractions: list[dict[str, Any]] = []

        for match in _FIELD_RE.finditer(text):
            line_no = _line_no(text, match.start())
            field = {
                "level": match.group(1),
                "name": match.group(2),
                "picture": match.group(3),
                "line": line_no,
            }
            fields.append(field)
            extractions.append({
                "extraction_id": f"copybook_{uuid.uuid4().hex[:8]}",
                "source_type": "cobol_copybook_field",
                "file_id": routed_file.file.file_id,
                "line_start": line_no,
                "line_end": line_no,
                "element_type": "schema_field",
                "payload": field,
                "evidence_source": "cobol_copybook_regex",
            })

        record_names = [field["name"] for field in fields if field["level"] == "01"]
        extractions.insert(0, {
            "extraction_id": f"copybook_{uuid.uuid4().hex[:8]}",
            "source_type": "cobol_copybook_record",
            "file_id": routed_file.file.file_id,
            "line_start": 1,
            "line_end": len(text.splitlines()) or 1,
            "element_type": "schema",
            "payload": {
                "record_names": record_names,
                "field_count": len(fields),
                "fields": fields[:250],
                "redefines": _matches(_REDEFINES_RE, text, ("field", "redefines")),
                "occurs": _matches(_OCCURS_RE, text, ("field", "count")),
            },
            "evidence_source": "cobol_copybook_regex",
        })

        return extractions


def _matches(pattern: re.Pattern[str], text: str, keys: tuple[str, ...]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for match in pattern.finditer(text):
        row = {key: match.group(idx + 1) for idx, key in enumerate(keys)}
        row["line"] = _line_no(text, match.start())
        rows.append(row)
    return rows


def _line_no(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1
