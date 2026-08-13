from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_json(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return path


def write_text(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def write_bytes(path: Path, content: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def write_artifact(workspace: Path, relative_path: str, content: str | bytes | dict[str, Any] | list[Any]) -> Path:
    path = workspace / relative_path
    if isinstance(content, bytes):
        return write_bytes(path, content)
    if isinstance(content, (dict, list)):
        return write_json(path, content)
    return write_text(path, content)