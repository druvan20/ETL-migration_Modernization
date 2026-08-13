from __future__ import annotations

import csv
import uuid
from pathlib import Path
from typing import Any

from app.Agents.analyse_code_agent.models.ingestion import RoutedFile
from app.Agents.analyse_code_agent.stages.stage_3_extraction.base_parser import BaseParser


class CSVParser(BaseParser):
    parser_key = "csv"

    async def parse(self, routed_file: RoutedFile) -> list[dict[str, Any]]:
        text = routed_file.file.absolute_path.read_text(encoding="utf-8", errors="ignore")
        sample = "\n".join(text.splitlines()[:100])
        try:
            dialect = csv.Sniffer().sniff(sample or text[:2048])
        except csv.Error:
            dialect = csv.excel

        rows = list(csv.reader(text.splitlines(), dialect))
        if not rows:
            return []

        header = rows[0]
        data_rows = rows[1:101]
        if not csv.Sniffer().has_header(sample or text[:2048]):
            header = [f"column_{idx + 1}" for idx in range(len(rows[0]))]
            data_rows = rows[:100]

        columns = [
            {
                "name": name.strip() or f"column_{idx + 1}",
                "data_type": _infer_type([row[idx] for row in data_rows if idx < len(row)]),
                "sample_values": [row[idx] for row in data_rows[:5] if idx < len(row)],
            }
            for idx, name in enumerate(header)
        ]

        table_name = Path(routed_file.file.relative_path).stem
        return [{
            "extraction_id": f"csv_{uuid.uuid4().hex[:8]}",
            "source_type": "csv_document",
            "file_id": routed_file.file.file_id,
            "line_start": 1,
            "line_end": len(text.splitlines()) or 1,
            "element_type": "schema",
            "payload": {
                "table_name": table_name,
                "delimiter": getattr(dialect, "delimiter", ","),
                "row_count_sampled": len(data_rows),
                "column_count": len(columns),
                "columns": columns,
            },
            "evidence_source": "csv_sample",
        }]


def _infer_type(values: list[str]) -> str:
    clean = [value.strip() for value in values if value is not None and value.strip() != ""]
    if not clean:
        return "string"
    if all(_is_int(value) for value in clean):
        return "integer"
    if all(_is_float(value) for value in clean):
        return "decimal"
    return "string"


def _is_int(value: str) -> bool:
    try:
        int(value)
        return True
    except ValueError:
        return False


def _is_float(value: str) -> bool:
    try:
        float(value)
        return True
    except ValueError:
        return False
