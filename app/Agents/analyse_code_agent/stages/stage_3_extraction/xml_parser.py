from __future__ import annotations

import uuid
import xml.etree.ElementTree as ET
from collections import Counter
from typing import Any

from app.Agents.analyse_code_agent.models.ingestion import RoutedFile
from app.Agents.analyse_code_agent.stages.stage_3_extraction.base_parser import BaseParser


class XMLParser(BaseParser):
    parser_key = "xml"

    async def parse(self, routed_file: RoutedFile) -> list[dict[str, Any]]:
        text = routed_file.file.absolute_path.read_text(encoding="utf-8", errors="ignore")
        try:
            root = ET.fromstring(text)
        except ET.ParseError as e:
            return [{
                "extraction_id": f"xml_{uuid.uuid4().hex[:8]}",
                "source_type": "xml_parse_failure",
                "file_id": routed_file.file.file_id,
                "line_start": getattr(e, "position", (1, 0))[0],
                "element_type": "unparseable",
                "payload": {"error": str(e), "raw": text[:500]},
                "evidence_source": "xml_elementtree",
            }]

        tag_counts = Counter(_strip_namespace(elem.tag) for elem in root.iter())
        namespaces = sorted({elem.tag[1:].split("}", 1)[0] for elem in root.iter() if elem.tag.startswith("{")})
        attribute_names = sorted({name for elem in root.iter() for name in elem.attrib})

        extractions: list[dict[str, Any]] = [{
            "extraction_id": f"xml_{uuid.uuid4().hex[:8]}",
            "source_type": "xml_document",
            "file_id": routed_file.file.file_id,
            "line_start": 1,
            "line_end": len(text.splitlines()) or 1,
            "element_type": "metadata",
            "payload": {
                "root_tag": _strip_namespace(root.tag),
                "namespaces": namespaces,
                "element_counts": dict(tag_counts.most_common(50)),
                "attribute_names": attribute_names[:100],
            },
            "evidence_source": "xml_elementtree",
        }]

        for elem in list(root.iter())[:200]:
            tag = _strip_namespace(elem.tag)
            if elem.attrib:
                extractions.append({
                    "extraction_id": f"xml_{uuid.uuid4().hex[:8]}",
                    "source_type": "xml_element",
                    "file_id": routed_file.file.file_id,
                    "element_type": "config",
                    "payload": {"tag": tag, "attributes": dict(elem.attrib)},
                    "evidence_source": "xml_elementtree",
                })
        return extractions


def _strip_namespace(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag
