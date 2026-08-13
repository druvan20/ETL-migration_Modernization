from __future__ import annotations

import pytest
from fastapi import HTTPException, status

from app.Agents.analyse_code_agent.api import routes
from app.Agents.analyse_code_agent.api.schemas import AnalyseRequest
from app.Agents.analyse_code_agent.core.exceptions import SourceConnectionError


@pytest.mark.asyncio
async def test_run_analyse_agent_returns_503_for_source_connection_error(monkeypatch):
    async def fail_run_agent(_state):
        raise SourceConnectionError("Git clone failed for repo 'https://github.com/example/repo.git'")

    monkeypatch.setattr(routes, "run_agent", fail_run_agent)

    req = AnalyseRequest(
        run_id="etl-repo-005",
        source={
            "type": "git",
            "repo_url": "https://github.com/example/repo.git",
            "branch": "main",
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        await routes.run_analyse_agent(req)

    assert exc_info.value.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert "could not reach the remote source" in exc_info.value.detail
    assert "'type': 'local'" in exc_info.value.detail
    assert "/app/workspace/input/<repo_name>" in exc_info.value.detail
