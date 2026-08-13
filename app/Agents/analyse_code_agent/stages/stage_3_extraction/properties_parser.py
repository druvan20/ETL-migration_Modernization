from __future__ import annotations

import re
import uuid
from typing import Any

from app.Agents.analyse_code_agent.models.ingestion import RoutedFile
from app.Agents.analyse_code_agent.stages.stage_3_extraction.base_parser import BaseParser

_PROPERTY_RE = re.compile(r"^\s*([^#!\s][^:=\s]*)\s*[:=]\s*(.*?)\s*$")


class JavaPropertiesParser(BaseParser):
    parser_key = "java_properties"

    async def parse(self, routed_file: RoutedFile) -> list[dict[str, Any]]:
        text = routed_file.file.absolute_path.read_text(encoding="utf-8", errors="ignore")
        properties: list[dict[str, Any]] = []
        endpoint_like: list[dict[str, Any]] = []

        for line_no, line in enumerate(text.splitlines(), start=1):
            match = _PROPERTY_RE.match(line)
            if not match:
                continue
            key, value = match.group(1), match.group(2)
            row = {"key": key, "value": value, "line": line_no}
            properties.append(row)
            lowered = value.lower()
            if "://" in value or lowered.startswith(("jdbc:", "mq:", "file:")):
                endpoint_like.append(row)

        return [{
            "extraction_id": f"prop_{uuid.uuid4().hex[:8]}",
            "source_type": "java_properties_document",
            "file_id": routed_file.file.file_id,
            "line_start": 1,
            "line_end": len(text.splitlines()) or 1,
            "element_type": "config",
            "payload": {
                "property_count": len(properties),
                "keys": [row["key"] for row in properties[:250]],
                "properties": properties[:250],
                "endpoint_like_values": endpoint_like[:50],
            },
            "evidence_source": "properties_regex",
        }]
