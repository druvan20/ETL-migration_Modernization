from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def assert_ref_points_to_file(ref: str | None) -> Path:
    assert ref, "Expected artifact ref to be set"
    path = Path(ref)
    assert path.is_file(), f"Expected artifact ref to point to a file: {ref}"
    return path


def assert_state_ref_points_to_file(state: Any, field_name: str) -> Path:
    return assert_ref_points_to_file(getattr(state, field_name))


def assert_manifest_contains(manifest_ref: str | None, **expected: Any) -> dict[str, Any]:
    manifest_path = assert_ref_points_to_file(manifest_ref)
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    for key, value in expected.items():
        assert payload.get(key) == value
    return payload


def assert_manifest_artifact_paths_exist(manifest_ref: str | None, key: str = "artifacts") -> dict[str, Any]:
    payload = assert_manifest_contains(manifest_ref)
    artifacts = payload.get(key, [])
    assert isinstance(artifacts, list), f"Expected manifest[{key!r}] to be a list"
    for artifact in artifacts:
        assert isinstance(artifact, dict), f"Expected artifact entry to be a dict: {artifact!r}"
        artifact_path = artifact.get("path") or artifact.get("ref")
        assert artifact_path, f"Expected artifact entry to include path/ref: {artifact!r}"
        assert Path(artifact_path).is_file(), f"Expected manifest artifact path to exist: {artifact_path}"
    return payload