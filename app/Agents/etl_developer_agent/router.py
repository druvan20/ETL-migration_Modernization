from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from app.Agents.etl_developer_agent.models import (
    Agent5RunResult,
    Agent5RunStatus,
    UploadedMockFile,
)
from app.Agents.etl_developer_agent.llm_client import Agent5LLMError
from app.Agents.etl_developer_agent.runner import Agent5InputError, Agent5Runner
from app.Agents.etl_developer_agent.status_store import agent5_status_store

router = APIRouter(prefix="/agent5", tags=["Agent 5"])


@router.post("/generate", response_model=Agent5RunResult)
async def generate_agent5_artifacts(
    files: list[UploadFile] = File(...),
    run_id: str | None = Form(default=None),
    repo_path: str | None = Form(default=None),
) -> Agent5RunResult:
    uploaded_files = [
        UploadedMockFile(filename=file.filename or "uploaded_file", content=await file.read())
        for file in files
    ]
    try:
        runner = Agent5Runner(status_callback=agent5_status_store.update)
        return await run_in_threadpool(runner.run, uploaded_files, run_id, repo_path)
    except Agent5InputError as exc:
        if run_id:
            agent5_status_store.update(
                run_id,
                status="FAILED",
                stage="VALIDATING_INPUT",
                message=str(exc),
            )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Agent5LLMError as exc:
        if run_id:
            agent5_status_store.update(
                run_id,
                status="FAILED",
                stage="LLM_GENERATION",
                message=str(exc),
            )
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        if run_id:
            agent5_status_store.update(
                run_id,
                status="FAILED",
                stage="UNEXPECTED_ERROR",
                message=str(exc),
            )
        raise HTTPException(status_code=500, detail=f"Agent 5 run failed unexpectedly: {exc}") from exc


@router.post("/runs/{run_id}/repair", response_model=Agent5RunResult)
async def repair_agent5_artifacts(
    run_id: str,
    repair_run_id: str | None = Form(default=None),
) -> Agent5RunResult:
    status_run_id = repair_run_id or f"{run_id}_repair"
    try:
        runner = Agent5Runner(status_callback=agent5_status_store.update)
        return await run_in_threadpool(runner.repair, run_id, repair_run_id)
    except Agent5InputError as exc:
        agent5_status_store.update(
            status_run_id,
            status="FAILED",
            stage="LOADING_PREVIOUS_RUN",
            message=str(exc),
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Agent5LLMError as exc:
        agent5_status_store.update(
            status_run_id,
            status="FAILED",
            stage="LLM_REPAIR",
            message=str(exc),
        )
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        agent5_status_store.update(
            status_run_id,
            status="FAILED",
            stage="UNEXPECTED_ERROR",
            message=str(exc),
        )
        raise HTTPException(status_code=500, detail=f"Agent 5 repair failed unexpectedly: {exc}") from exc


@router.get("/runs/{run_id}/status", response_model=Agent5RunStatus)
def get_agent5_run_status(run_id: str) -> Agent5RunStatus:
    status = agent5_status_store.get(run_id)
    if not status:
        raise HTTPException(status_code=404, detail=f"No Agent 5 status found for run_id={run_id}")
    return status
