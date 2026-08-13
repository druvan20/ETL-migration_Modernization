from __future__ import annotations

import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


LLM_ENV_VARS = (
    "OPENAI_API_KEY",
    "AZURE_OPENAI_API_KEY",
    "AZURE_OPENAI_ENDPOINT",
    "AGENT4_ENABLE_LLM_GENERATION",
    "AGENT5_LLM_ENABLED",
)


@pytest.fixture(autouse=True)
def restore_llm_env(monkeypatch: pytest.MonkeyPatch):
    snapshot = {name: None for name in LLM_ENV_VARS}
    for name in LLM_ENV_VARS:
        snapshot[name] = __import__("os").environ.get(name)

    yield

    for name, value in snapshot.items():
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)


@pytest.fixture
def workspace_path(tmp_path: Path) -> Path:
    workspace = tmp_path / "workspace" / "run-001"
    workspace.mkdir(parents=True, exist_ok=True)
    return workspace
