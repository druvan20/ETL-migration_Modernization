# filename: app/Agents/analyse_code_agent/tests/unit/test_source_connector.py
from __future__ import annotations

import subprocess

import pytest

from app.Agents.analyse_code_agent.core.exceptions import SourceConnectionError
from app.Agents.analyse_code_agent.stages.stage_1_ingestion import source_connector
from app.Agents.analyse_code_agent.stages.stage_1_ingestion.source_connector import GitConnector


def test_git_connector_accepts_token_from_credentials():
    connector = source_connector.get_connector(
        {
            "type": "github",
            "repo_url": "https://github.com/example/private-repo.git",
            "branch": "main",
            "credentials": {"token": "secret-token"},
        }
    )

    assert isinstance(connector, GitConnector)
    assert connector.pat == "secret-token"


def test_private_git_connector_requires_token():
    with pytest.raises(SourceConnectionError, match="access token"):
        source_connector.get_connector(
            {
                "type": "github",
                "repo_url": "https://github.com/example/private-repo.git",
                "branch": "main",
                "is_private": True,
            }
        )


@pytest.mark.asyncio
async def test_git_connector_reports_sanitized_clone_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(source_connector.shutil, "which", lambda _: "git")

    def fail_clone(*args, **kwargs):
        raise subprocess.CalledProcessError(
            returncode=128,
            cmd=args[0],
            stderr=(
                "fatal: could not read Username for "
                "'https://oauth2:secret-token@github.com': No such device or address"
            ),
        )

    monkeypatch.setattr(source_connector.subprocess, "run", fail_clone)

    connector = GitConnector(
        repo_url="https://github.com/example/private-repo.git",
        branch="main",
        pat="secret-token",
    )

    with pytest.raises(SourceConnectionError) as exc_info:
        await connector.copy_to_workspace(tmp_path / "repo")

    message = str(exc_info.value)
    assert "Git clone failed" in message
    assert "exit code 128" in message
    assert "secret-token" not in message
    assert "https://***:***@github.com" in message
