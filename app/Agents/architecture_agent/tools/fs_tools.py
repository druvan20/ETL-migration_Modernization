"""Filesystem helpers for Agent 4 artifacts."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from app.Agents.architecture_agent.logging_utils import get_logger

logger = get_logger(__name__)


def ensure_dir(path: str | Path) -> Path:
    """Create a directory if needed and return it as a Path."""
    dir_path = Path(path)
    try:
        dir_path.mkdir(parents=True, exist_ok=True)
        logger.debug("Ensured directory exists: %s.", dir_path)
    except OSError as exc:
        logger.exception("Failed to create directory: %s.", dir_path)
        raise OSError(f"Failed to create directory '{dir_path}': {exc}") from exc
    return dir_path


def read_artifact(path: str | Path) -> Any:
    """Read a JSON or text/Markdown artifact."""
    artifact_path = Path(path)
    try:
        if artifact_path.suffix.lower() == ".json":
            logger.debug("Reading JSON artifact: %s.", artifact_path)
            with artifact_path.open("r", encoding="utf-8") as file_obj:
                return json.load(file_obj)

        logger.debug("Reading text artifact: %s.", artifact_path)
        return artifact_path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        logger.exception("Artifact not found: %s.", artifact_path)
        raise FileNotFoundError(f"Artifact not found at '{artifact_path}'") from exc
    except json.JSONDecodeError as exc:
        logger.exception("Invalid JSON artifact: %s.", artifact_path)
        raise ValueError(f"Invalid JSON artifact at '{artifact_path}': {exc}") from exc
    except OSError as exc:
        logger.exception("Failed to read artifact: %s.", artifact_path)
        raise OSError(f"Failed to read artifact '{artifact_path}': {exc}") from exc


def write_artifact(path: str | Path, content: Any) -> Path:
    """Atomically write a JSON or text/Markdown artifact."""
    artifact_path = Path(path)
    ensure_dir(artifact_path.parent)

    if artifact_path.suffix.lower() == ".json":
        payload = json.dumps(content, indent=2, sort_keys=True) + "\n"
    elif isinstance(content, str):
        payload = content
    else:
        raise TypeError(
            f"Content for non-JSON artifact '{artifact_path}' must be a string."
        )

    temp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=artifact_path.parent,
            delete=False,
        ) as temp_file:
            temp_file.write(payload)
            temp_file.flush()
            os.fsync(temp_file.fileno())
            temp_path = temp_file.name

        os.replace(temp_path, artifact_path)
        logger.debug("Wrote artifact atomically: %s.", artifact_path)
    except OSError as exc:
        logger.exception("Failed to write artifact: %s.", artifact_path)
        raise OSError(f"Failed to write artifact '{artifact_path}': {exc}") from exc
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)

    return artifact_path
