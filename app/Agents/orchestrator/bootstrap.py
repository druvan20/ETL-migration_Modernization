from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional
from uuid import uuid4

from pydantic import BaseModel, Field

from app.Agents.orchestrator.config import OrchestratorConfig, load_orchestrator_config
from app.Agents.orchestrator.routing import resolve_node_for_agent
from app.mmis_global_state import (
    AgentName,
    ExecutionMode,
    MMISGlobalState,
    PipelineRunEvent,
)


class BootstrapOptions(BaseModel):
    """Inputs used to seed an MMIS orchestrator run."""

    run_id: Optional[str] = None
    thread_id: Optional[str] = None
    mode: Optional[ExecutionMode] = None
    entry_agent: AgentName = AgentName.AGENT_1
    stop_after_agent: Optional[AgentName] = None
    target_config: dict[str, Any] = Field(default_factory=dict)
    trace_context: dict[str, Any] = Field(default_factory=dict)
    invoked_by: Optional[str] = None


def create_initial_state(
    options: BootstrapOptions | None = None,
    config: OrchestratorConfig | None = None,
) -> MMISGlobalState:
    """Create the initial global state for a full or partial orchestrator run."""

    options = options or BootstrapOptions()
    config = config or load_orchestrator_config()

    mode = options.mode or config.mode
    run_id = options.run_id or _generate_run_id()
    thread_id = options.thread_id or _build_thread_id(
        mode=mode,
        entry_agent=options.entry_agent,
        run_id=run_id,
    )
    workspace_path = str(config.workspace_root / run_id)

    trace_context = {
        "run_id": run_id,
        "thread_id": thread_id,
        "mode": mode.value,
        "entry_agent": options.entry_agent.value,
        **options.trace_context,
    }

    state = MMISGlobalState(
        run_id=run_id,
        thread_id=thread_id,
        mode=mode,
        entry_agent=options.entry_agent,
        stop_after_agent=options.stop_after_agent,
        workspace_path=workspace_path,
        target_config=options.target_config,
        trace_context=trace_context,
    )
    state.pipeline_run_history.append(
        PipelineRunEvent(
            node_name="bootstrap",
            status="INITIALISED",
            timestamp=_utc_now(),
            trigger=options.invoked_by or "bootstrap",
            details={
                "mode": mode.value,
                "entry_agent": options.entry_agent.value,
                "stop_after_agent": (
                    options.stop_after_agent.value
                    if options.stop_after_agent
                    else None
                ),
                "workspace_path": workspace_path,
            },
        ),
    )
    return state


def create_dev_agent_state(
    agent_name: AgentName | str,
    *,
    config: OrchestratorConfig | None = None,
    run_id: Optional[str] = None,
    stop_after_agent: AgentName | str | None = None,
    target_config: Optional[dict[str, Any]] = None,
    invoked_by: Optional[str] = None,
) -> MMISGlobalState:
    """Create state for a developer running one agent in isolation."""

    entry_agent = AgentName(agent_name)
    stop_agent = AgentName(stop_after_agent) if stop_after_agent else entry_agent
    return create_initial_state(
        BootstrapOptions(
            run_id=run_id,
            mode=ExecutionMode.DEV,
            entry_agent=entry_agent,
            stop_after_agent=stop_agent,
            target_config=target_config or {},
            invoked_by=invoked_by,
        ),
        config=config,
    )


def get_entry_node_for_state(state: MMISGlobalState) -> str:
    """Return the graph entry node for a bootstrapped state."""

    return resolve_node_for_agent(state.entry_agent)


def _generate_run_id() -> str:
    return f"run_{uuid4().hex[:12]}"


def _build_thread_id(
    *,
    mode: ExecutionMode,
    entry_agent: AgentName,
    run_id: str,
) -> str:
    return f"{mode.value}_{entry_agent.value}_{run_id}"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
