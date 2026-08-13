from __future__ import annotations

import re
import uuid
from typing import Any

from app.Agents.analyse_code_agent.models.ingestion import RoutedFile
from app.Agents.analyse_code_agent.stages.stage_3_extraction.base_parser import BaseParser

_PACKAGE_RE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.MULTILINE)
_IMPORT_RE = re.compile(r"^\s*import\s+(?:static\s+)?([\w.*]+)\s*;", re.MULTILINE)
_TYPE_RE = re.compile(
    r"^\s*(?:public|private|protected|abstract|final|static|\s)*\b(class|interface|enum)\s+([A-Za-z_][\w]*)",
    re.MULTILINE,
)
_METHOD_RE = re.compile(
    r"^\s*(?:public|private|protected|static|final|synchronized|abstract|native|\s)+"
    r"([\w<>\[\].?,\s]+?)\s+([A-Za-z_][\w]*)\s*\(([^)]*)\)\s*(?:throws\s+[^{;]+)?[;{]",
    re.MULTILINE,
)
_ANNOTATION_RE = re.compile(r"^\s*@([A-Za-z_][\w.]*)(?:\((.*?)\))?\s*$")
_HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
_BASE_URL_RE = re.compile(r"\.baseUrl\s*\(\s*\"([^\"]+)\"\s*\)")
_ANDROID_COMPONENT_RE = re.compile(r"\bextends\s+(Activity|AppCompatActivity|Fragment|Service|BroadcastReceiver)\b")
_CONTROL_METHOD_NAMES = {"if", "for", "while", "switch", "catch", "return", "new"}


class JavaParser(BaseParser):
    parser_key = "java"

    async def parse(self, routed_file: RoutedFile) -> list[dict[str, Any]]:
        text = routed_file.file.absolute_path.read_text(encoding="utf-8", errors="ignore")
        lines = text.splitlines()
        extractions: list[dict[str, Any]] = []

        package = _first_group(_PACKAGE_RE, text)
        if package:
            extractions.append(_extraction(
                routed_file, "java_package", "metadata", text, 0,
                {"package": package},
            ))

        for match in _IMPORT_RE.finditer(text):
            extractions.append(_extraction(
                routed_file, "java_import", "dependency", text, match.start(),
                {"import": match.group(1)},
            ))

        for match in _TYPE_RE.finditer(text):
            payload = {
                "kind": match.group(1),
                "name": match.group(2),
                "package": package,
                "android_component": _android_component_near(text, match.end()),
            }
            extractions.append(_extraction(
                routed_file, "java_type", "metadata", text, match.start(), payload,
            ))

        pending_annotations: list[dict[str, Any]] = []
        for line_no, line in enumerate(lines, start=1):
            annotation = _parse_annotation(line)
            if annotation:
                pending_annotations.append({**annotation, "line": line_no})
                continue

            method = _parse_method(line)
            if not method:
                if line.strip() and not line.strip().startswith("//"):
                    pending_annotations = []
                continue

            annotations = pending_annotations
            pending_annotations = []
            method_payload = {
                **method,
                "package": package,
                "annotations": annotations,
            }
            extractions.append({
                "extraction_id": f"java_{uuid.uuid4().hex[:8]}",
                "source_type": "java_method",
                "file_id": routed_file.file.file_id,
                "line_start": line_no,
                "line_end": line_no,
                "element_type": "transformation",
                "payload": method_payload,
                "evidence_source": "java_regex",
            })

            http_annotation = next(
                (a for a in annotations if a["name"].split(".")[-1].upper() in _HTTP_METHODS),
                None,
            )
            if http_annotation:
                extractions.append({
                    "extraction_id": f"java_{uuid.uuid4().hex[:8]}",
                    "source_type": "java_api_endpoint",
                    "file_id": routed_file.file.file_id,
                    "line_start": http_annotation["line"],
                    "line_end": line_no,
                    "element_type": "transformation",
                    "payload": {
                        **method_payload,
                        "http_method": http_annotation["name"].split(".")[-1].upper(),
                        "path": _annotation_value(http_annotation.get("args")),
                    },
                    "evidence_source": "java_regex",
                })

        for match in _BASE_URL_RE.finditer(text):
            extractions.append(_extraction(
                routed_file,
                "java_base_url",
                "config",
                text,
                match.start(),
                {"base_url": match.group(1)},
            ))

        return extractions


def _parse_annotation(line: str) -> dict[str, Any] | None:
    match = _ANNOTATION_RE.match(line)
    if not match:
        return None
    return {"name": match.group(1), "args": match.group(2)}


def _parse_method(line: str) -> dict[str, Any] | None:
    match = _METHOD_RE.match(line)
    if not match:
        return None
    method_name = match.group(2)
    if method_name in _CONTROL_METHOD_NAMES:
        return None
    return {
        "return_type": " ".join(match.group(1).split()),
        "method_name": method_name,
        "parameters": _parameters(match.group(3)),
    }


def _parameters(raw: str) -> list[dict[str, str]]:
    params: list[dict[str, str]] = []
    for part in [p.strip() for p in raw.split(",") if p.strip()]:
        cleaned = re.sub(r"@\w+(?:\([^)]*\))?\s*", "", part).strip()
        bits = cleaned.split()
        if len(bits) >= 2:
            params.append({"type": " ".join(bits[:-1]), "name": bits[-1]})
        else:
            params.append({"raw": cleaned})
    return params


def _annotation_value(args: str | None) -> str | None:
    if not args:
        return None
    match = re.search(r'"([^"]*)"', args)
    if match:
        return match.group(1)
    return args.strip()


def _android_component_near(text: str, offset: int) -> str | None:
    snippet = text[offset: offset + 200]
    match = _ANDROID_COMPONENT_RE.search(snippet)
    return match.group(1) if match else None


def _first_group(pattern: re.Pattern[str], text: str) -> str | None:
    match = pattern.search(text)
    return match.group(1) if match else None


def _extraction(
    routed_file: RoutedFile,
    source_type: str,
    element_type: str,
    text: str,
    offset: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    line_no = text.count("\n", 0, offset) + 1
    return {
        "extraction_id": f"java_{uuid.uuid4().hex[:8]}",
        "source_type": source_type,
        "file_id": routed_file.file.file_id,
        "line_start": line_no,
        "line_end": line_no,
        "element_type": element_type,
        "payload": payload,
        "evidence_source": "java_regex",
    }
