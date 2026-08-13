from __future__ import annotations

import json
import uuid
from typing import Any

from app.Agents.analyse_code_agent.models.ingestion import RoutedFile
from app.Agents.analyse_code_agent.stages.stage_3_extraction.base_parser import BaseParser


class JSONParser(BaseParser):
    parser_key = "json"

    async def parse(self, routed_file: RoutedFile) -> list[dict[str, Any]]:
        text = routed_file.file.absolute_path.read_text(encoding="utf-8", errors="ignore")
        try:
            doc = json.loads(text)
        except json.JSONDecodeError as e:
            return [{
                "extraction_id": f"json_{uuid.uuid4().hex[:8]}",
                "source_type": "json_parse_failure",
                "file_id": routed_file.file.file_id,
                "line_start": e.lineno,
                "element_type": "unparseable",
                "payload": {"error": str(e), "raw": text[:500]},
                "evidence_source": "json_stdlib",
            }]

        paths = list(_walk_json(doc))
        return [{
            "extraction_id": f"json_{uuid.uuid4().hex[:8]}",
            "source_type": "json_document",
            "file_id": routed_file.file.file_id,
            "line_start": 1,
            "line_end": len(text.splitlines()) or 1,
            "element_type": "config",
            "payload": {
                "root_type": type(doc).__name__,
                "top_level_keys": list(doc.keys()) if isinstance(doc, dict) else [],
                "field_paths": paths[:250],
                "endpoint_like_values": _endpoint_values(paths),
            },
            "evidence_source": "json_stdlib",
        }]


def _walk_json(value: Any, prefix: str = "$") -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}"
            rows.append({"path": path, "type": type(child).__name__, "sample": _sample(child)})
            rows.extend(_walk_json(child, path))
    elif isinstance(value, list):
        rows.append({"path": prefix, "type": "list", "length": len(value)})
        for idx, child in enumerate(value[:20]):
            rows.extend(_walk_json(child, f"{prefix}[{idx}]"))
    return rows


def _sample(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return None
    text = str(value)
    return text[:120]


def _endpoint_values(paths: list[dict[str, Any]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for row in paths:
        sample = row.get("sample")
        if not isinstance(sample, str):
            continue
        lowered = sample.lower()
        if "://" in sample or lowered.startswith(("jdbc:", "mq:", "file:")):
            out.append({"path": row["path"], "value": sample})
    return out[:50]
