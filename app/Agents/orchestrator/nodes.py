from __future__ import annotations

import inspect
import logging
import time
from collections.abc import Callable
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Iterator, Optional

from app.Agents.orchestrator.artifacts import (
    enforce_artifact_ref_ownership,
    get_artifact_refs,
)
from app.Agents.orchestrator.config import GateID
from app.Agents.orchestrator.errors import (
    AgentExecutionError,
    AgentReviewPending,
    OrchestratorError,
    record_error,
)
from app.Agents.orchestrator.gates import create_pending_gate
from app.Agents.orchestrator.open_questions import refresh_open_questions_for_node
from app.Agents.orchestrator.run_logging import append_agent_log, append_run_log
from app.Agents.orchestrator.state_validation import (
    enforce_protected_state_fields,
    get_protected_state_fields,
)
from app.mmis_global_state import (
    AgentName,
    GateRecord,
    GateStatus,
    MacroReviewPhase,
    MMISGlobalState,
    PipelineRunEvent,
    RunStatus,
)

try:
    from app.observability import agent_span, set_span_attributes
except ModuleNotFoundError:
    @contextmanager
    def agent_span(*args: Any, **kwargs: Any) -> Iterator[None]:
        yield None

    def set_span_attributes(**attrs: Any) -> None:
        return None


AgentEntrypoint = Callable[[MMISGlobalState], MMISGlobalState | Awaitable[MMISGlobalState]]
logger = logging.getLogger(__name__)


async def ingestion_node(state: MMISGlobalState) -> MMISGlobalState:
    """Compatibility shim; Analyse Code Agent owns ingestion in the current pipeline."""

    return await _run_node(
        state,
        node_name="ingestion",
        status=RunStatus.INGESTING,
        agent_name="ingestion",
        phase="ingestion",
        entrypoint=None,
    )


async def agent_1_node(state: MMISGlobalState) -> MMISGlobalState:
    from app.Agents.analyse_code_agent.agent import run_agent

    return await _run_node(
        state,
        node_name="agent_1",
        status=RunStatus.ANALYSING,
        agent_name="analyse_code_agent",
        phase="reverse_engineering",
        entrypoint=run_agent,
    )


async def agent_2_node(state: MMISGlobalState) -> MMISGlobalState:
    from app.Agents.document_code_agent.agent import run

    return await _run_node(
        state,
        node_name="agent_2",
        status=RunStatus.DOCUMENTING,
        agent_name="document_code_agent",
        phase="reverse_engineering",
        entrypoint=run,
    )


def human_gateway_node(state: MMISGlobalState) -> MMISGlobalState:
    return _run_gate_node(
        state,
        node_name="human_gateway",
        gate_id=GateID.HUMAN_GATEWAY,
        phase="human_review",
    )


async def agent_3_node(state: MMISGlobalState) -> MMISGlobalState:
    from app.Agents.business_analysis_agent.agent import run

    return await _run_node(
        state,
        node_name="agent_3",
        status=RunStatus.DESIGNING,
        agent_name="business_analysis_agent",
        phase="forward_engineering",
        entrypoint=run,
    )


def macro_gate_3_node(state: MMISGlobalState) -> MMISGlobalState:
    return _run_macro_review_gateway_node(
        state,
        MacroReviewPhase.FUTURE_STATE,
    )


def macro_review_gateway_node(state: MMISGlobalState) -> MMISGlobalState:
    return _run_macro_review_gateway_node(
        state,
        _macro_review_phase_for_state(state),
    )


async def agent_4_node(state: MMISGlobalState) -> MMISGlobalState:
    from app.Agents.architecture_agent.agent import run

    return await _run_node(
        state,
        node_name="agent_4",
        status=RunStatus.PLANNING,
        agent_name="architecture_agent",
        phase="forward_engineering",
        entrypoint=run,
    )


def macro_gate_4_node(state: MMISGlobalState) -> MMISGlobalState:
    return _run_macro_review_gateway_node(
        state,
        MacroReviewPhase.ARCHITECTURE,
    )


def macro_gate_5_node(state: MMISGlobalState) -> MMISGlobalState:
    return _run_macro_review_gateway_node(
        state,
        MacroReviewPhase.IMPLEMENTATION,
    )


async def agent_5_node(state: MMISGlobalState) -> MMISGlobalState:
    from app.Agents.etl_developer_agent.orchestrator_adapter import run

    return await _run_node(
        state,
        node_name="agent_5",
        status=RunStatus.GENERATING,
        agent_name="etl_developer_agent",
        phase="forward_engineering",
        entrypoint=run,
    )


def completed_node(state: MMISGlobalState) -> MMISGlobalState:
    with agent_span(
        "completed",
        agent_name="global_orchestrator",
        pipeline_id=state.run_id,
        phase="terminal",
    ):
        state.status = RunStatus.COMPLETED
        _append_run_event(state, "completed", "COMPLETED")
        _persist_state_snapshot(state)
        set_span_attributes(
            **{
                "orchestrator.node": "completed",
                "orchestrator.status": state.status.value,
            },
        )
        return state


def failed_node(state: MMISGlobalState) -> MMISGlobalState:
    with agent_span(
        "failed",
        agent_name="global_orchestrator",
        pipeline_id=state.run_id,
        phase="terminal",
    ):
        state.status = RunStatus.FAILED
        _append_run_event(state, "failed", "FAILED")
        _persist_state_snapshot(state)
        set_span_attributes(
            **{
                "orchestrator.node": "failed",
                "orchestrator.status": state.status.value,
            },
        )
        return state


async def _run_node(
    state: MMISGlobalState,
    *,
    node_name: str,
    status: RunStatus,
    agent_name: str,
    phase: str,
    entrypoint: Optional[AgentEntrypoint],
) -> MMISGlobalState:
    started_at = time.perf_counter()
    with agent_span(
        node_name,
        agent_name=agent_name,
        pipeline_id=state.run_id,
        phase=phase,
    ):
        state.status = status
        _append_run_event(state, node_name, "STARTED")
        logger.info(
            "event=orchestrator_node_start run_id=%s node=%s agent=%s phase=%s status=%s",
            state.run_id,
            node_name,
            agent_name,
            phase,
            state.status.value,
        )
        append_run_log(
            state,
            "orchestrator_node_start",
            node=node_name,
            agent=agent_name,
            phase=phase,
            status=state.status.value,
        )
        append_agent_log(
            state,
            node_name,
            "node_start",
            agent=agent_name,
            phase=phase,
            status=state.status.value,
        )
        _persist_state_snapshot(state)
        logger.info(
            "event=orchestrator_node_start run_id=%s node=%s agent=%s phase=%s status=%s",
            state.run_id,
            node_name,
            agent_name,
            phase,
            state.status.value,
        )
        append_run_log(
            state,
            "orchestrator_node_start",
            node=node_name,
            agent=agent_name,
            phase=phase,
            status=state.status.value,
        )
        append_agent_log(
            state,
            node_name,
            "node_start",
            agent=agent_name,
            phase=phase,
            status=state.status.value,
        )
        set_span_attributes(
            **{
                "orchestrator.node": node_name,
                "orchestrator.status": state.status.value,
            },
        )

        current_state = state
        before_refs = get_artifact_refs(state)
        try:
            if entrypoint is None:
                raise NotImplementedError(
                    f"{agent_name} entrypoint is not wired yet"
                )
            before_protected_fields = get_protected_state_fields(state)
            result = entrypoint(state)
            if inspect.isawaitable(result):
                updated_state = await result
            else:
                updated_state = result
            current_state = updated_state
            enforce_protected_state_fields(
                before_protected_fields,
                updated_state,
                owner_node=node_name,
            )
            if node_name == "agent_1":
                _redact_source_credentials(updated_state)
            enforce_artifact_ref_ownership(
                before_refs,
                updated_state,
                owner_node=node_name,
            )
            refresh_open_questions_for_node(updated_state, node_name)
            _append_run_event(updated_state, node_name, "COMPLETED")
            duration_ms = int((time.perf_counter() - started_at) * 1000)
            changed_artifacts = _changed_artifact_ref_keys(before_refs, get_artifact_refs(updated_state))
            logger.info(
                "event=orchestrator_node_completed run_id=%s node=%s agent=%s status=%s duration_ms=%s changed_artifacts=%s open_questions=%s errors=%s",
                updated_state.run_id,
                node_name,
                agent_name,
                updated_state.status.value,
                duration_ms,
                changed_artifacts,
                _open_question_count(updated_state),
                len(updated_state.errors),
            )
            append_run_log(
                updated_state,
                "orchestrator_node_completed",
                node=node_name,
                agent=agent_name,
                status=updated_state.status.value,
                duration_ms=duration_ms,
                changed_artifacts=changed_artifacts,
                open_questions=_open_question_count(updated_state),
                errors=len(updated_state.errors),
            )
            append_agent_log(
                updated_state,
                node_name,
                "node_completed",
                agent=agent_name,
                status=updated_state.status.value,
                duration_ms=duration_ms,
                changed_artifacts=changed_artifacts,
                open_questions=_open_question_count(updated_state),
                errors=len(updated_state.errors),
            )
            _persist_state_snapshot(updated_state)
            return updated_state
        except AgentReviewPending as exc:
            current_state = current_state.model_copy(deep=True)
            _open_agent_review_gate(current_state, exc)
            _append_run_event(current_state, node_name, "PENDING_REVIEW")
            duration_ms = int((time.perf_counter() - started_at) * 1000)
            logger.info(
                "event=orchestrator_node_pending_review run_id=%s node=%s agent=%s status=%s duration_ms=%s gate_id=%s message=%s",
                current_state.run_id,
                node_name,
                agent_name,
                current_state.status.value,
                duration_ms,
                GateID.AGENT_4_REVIEW.value,
                exc.message,
            )
            append_run_log(
                current_state,
                "orchestrator_node_pending_review",
                node=node_name,
                agent=agent_name,
                status=current_state.status.value,
                duration_ms=duration_ms,
                gate_id=GateID.AGENT_4_REVIEW.value,
                message=exc.message,
            )
            append_agent_log(
                current_state,
                node_name,
                "node_pending_review",
                agent=agent_name,
                status=current_state.status.value,
                duration_ms=duration_ms,
                gate_id=GateID.AGENT_4_REVIEW.value,
                message=exc.message,
            )
            _persist_state_snapshot(current_state)
            return current_state
        except OrchestratorError as exc:
            record_error(current_state, exc, node_name=node_name)
            _append_run_event(current_state, node_name, "FAILED")
            duration_ms = int((time.perf_counter() - started_at) * 1000)
            logger.error(
                "event=orchestrator_node_failed run_id=%s node=%s agent=%s status=%s duration_ms=%s error_type=%s error=%s",
                current_state.run_id,
                node_name,
                agent_name,
                current_state.status.value,
                duration_ms,
                type(exc).__name__,
                exc,
            )
            append_run_log(
                current_state,
                "orchestrator_node_failed",
                node=node_name,
                agent=agent_name,
                status=current_state.status.value,
                duration_ms=duration_ms,
                error_type=type(exc).__name__,
                error=str(exc),
            )
            append_agent_log(
                current_state,
                node_name,
                "node_failed",
                agent=agent_name,
                status=current_state.status.value,
                duration_ms=duration_ms,
                error_type=type(exc).__name__,
                error=str(exc),
            )
            _persist_state_snapshot(current_state)
            duration_ms = int((time.perf_counter() - started_at) * 1000)
            logger.error(
                "event=orchestrator_node_failed run_id=%s node=%s agent=%s status=%s duration_ms=%s error_type=%s error=%s",
                current_state.run_id,
                node_name,
                agent_name,
                current_state.status.value,
                duration_ms,
                type(exc).__name__,
                exc,
            )
            append_run_log(
                current_state,
                "orchestrator_node_failed",
                node=node_name,
                agent=agent_name,
                status=current_state.status.value,
                duration_ms=duration_ms,
                error_type=type(exc).__name__,
                error=str(exc),
            )
            append_agent_log(
                current_state,
                node_name,
                "node_failed",
                agent=agent_name,
                status=current_state.status.value,
                duration_ms=duration_ms,
                error_type=type(exc).__name__,
                error=str(exc),
            )
            return current_state
        except Exception as exc:
            error = AgentExecutionError(
                agent_name,
                str(exc),
                original_error=exc,
            )
            record_error(state, error, node_name=node_name)
            _append_run_event(state, node_name, "FAILED")
            duration_ms = int((time.perf_counter() - started_at) * 1000)
            logger.error(
                "event=orchestrator_node_failed run_id=%s node=%s agent=%s status=%s duration_ms=%s error_type=%s error=%s",
                state.run_id,
                node_name,
                agent_name,
                state.status.value,
                duration_ms,
                type(exc).__name__,
                exc,
                exc_info=True,
            )
            append_run_log(
                state,
                "orchestrator_node_failed",
                node=node_name,
                agent=agent_name,
                status=state.status.value,
                duration_ms=duration_ms,
                error_type=type(exc).__name__,
                error=str(exc),
            )
            append_agent_log(
                state,
                node_name,
                "node_failed",
                agent=agent_name,
                status=state.status.value,
                duration_ms=duration_ms,
                error_type=type(exc).__name__,
                error=str(exc),
            )
            _persist_state_snapshot(state)
            duration_ms = int((time.perf_counter() - started_at) * 1000)
            logger.error(
                "event=orchestrator_node_failed run_id=%s node=%s agent=%s status=%s duration_ms=%s error_type=%s error=%s",
                state.run_id,
                node_name,
                agent_name,
                state.status.value,
                duration_ms,
                type(exc).__name__,
                exc,
                exc_info=True,
            )
            append_run_log(
                state,
                "orchestrator_node_failed",
                node=node_name,
                agent=agent_name,
                status=state.status.value,
                duration_ms=duration_ms,
                error_type=type(exc).__name__,
                error=str(exc),
            )
            append_agent_log(
                state,
                node_name,
                "node_failed",
                agent=agent_name,
                status=state.status.value,
                duration_ms=duration_ms,
                error_type=type(exc).__name__,
                error=str(exc),
            )
            return state


def _open_agent_review_gate(
    state: MMISGlobalState,
    pending: AgentReviewPending,
) -> None:
    review_phase = (
        MacroReviewPhase(pending.review_phase)
        if pending.review_phase
        else MacroReviewPhase.ARCHITECTURE
    )
    amendments: list[dict[str, Any]] = []
    if pending.draft_plan_path:
        amendments.append(
            {
                "artifact_ref": pending.draft_plan_path,
                "section": "Architecture Agent Draft Migration Plan",
                "field_path": "agent_4_draft_plan",
                "comment": "Review this Architecture Agent draft before build spec and final architecture artifacts are generated.",
            }
        )
    if pending.draft_review_manifest_path:
        amendments.append(
            {
                "artifact_ref": pending.draft_review_manifest_path,
                "section": "Architecture Agent Draft Review Manifest",
                "field_path": "agent_4_review_manifest",
                "comment": "Structured review manifest for the Architecture Agent draft package.",
            }
        )
    if pending.checkpoint_path:
        amendments.append(
            {
                "artifact_ref": pending.checkpoint_path,
                "section": "Architecture Agent Checkpoint",
                "field_path": "agent_4_checkpoint",
                "comment": "Internal checkpoint used to resume Architecture Agent after this review decision.",
            }
        )

    state.gates[GateID.AGENT_4_REVIEW.value] = GateRecord(
        gate_id=GateID.AGENT_4_REVIEW.value,
        status=GateStatus.PENDING,
        review_phase=review_phase,
        target_agent=AgentName.AGENT_4,
        notes=pending.message,
        amendments=amendments,
        created_at=_utc_now(),
    )
    state.current_review_phase = review_phase
    state.status = RunStatus.PENDING_REVIEW
    logger.info(
        "event=hitl_gate_opened run_id=%s gate_id=%s review_phase=%s target_agent=%s amendments=%s message=%s",
        state.run_id,
        GateID.AGENT_4_REVIEW.value,
        review_phase.value,
        AgentName.AGENT_4.value,
        len(amendments),
        pending.message,
    )
    append_run_log(
        state,
        "agent_4_review_gate_opened",
        log_name="hitl",
        gate_id=GateID.AGENT_4_REVIEW.value,
        review_phase=review_phase.value,
        target_agent=AgentName.AGENT_4.value,
        amendments=len(amendments),
        message=pending.message,
    )
    append_run_log(
        state,
        "agent_4_review_gate_opened",
        gate_id=GateID.AGENT_4_REVIEW.value,
        review_phase=review_phase.value,
        target_agent=AgentName.AGENT_4.value,
        amendments=len(amendments),
        message=pending.message,
    )

def _run_gate_node(
    state: MMISGlobalState,
    *,
    node_name: str,
    gate_id: GateID,
    phase: str,
    review_phase: MacroReviewPhase | None = None,
) -> MMISGlobalState:
    with agent_span(
        node_name,
        agent_name="global_orchestrator",
        pipeline_id=state.run_id,
        phase=phase,
        gate_id=gate_id.value,
        review_phase=review_phase.value if review_phase else None,
    ):
        _append_run_event(state, node_name, "PENDING_REVIEW")
        create_pending_gate(state, gate_id, review_phase=review_phase)
        logger.info(
            "event=hitl_gate_opened run_id=%s node=%s gate_id=%s review_phase=%s status=%s",
            state.run_id,
            node_name,
            gate_id.value,
            review_phase.value if review_phase else None,
            state.status.value,
        )
        append_run_log(
            state,
            "hitl_gate_opened",
            log_name="hitl",
            node=node_name,
            gate_id=gate_id.value,
            review_phase=review_phase.value if review_phase else None,
            status=state.status.value,
        )
        append_run_log(
            state,
            "hitl_gate_opened",
            node=node_name,
            gate_id=gate_id.value,
            review_phase=review_phase.value if review_phase else None,
            status=state.status.value,
        )
        _persist_state_snapshot(state)
        set_span_attributes(
            **{
                "orchestrator.node": node_name,
                "orchestrator.gate_id": gate_id.value,
                "orchestrator.status": state.status.value,
            },
        )
        return state


def _run_macro_review_gateway_node(
    state: MMISGlobalState,
    review_phase: MacroReviewPhase,
) -> MMISGlobalState:
    state.current_review_phase = review_phase
    return _run_gate_node(
        state,
        node_name="macro_review_gateway",
        gate_id=GateID.MACRO_REVIEW_GATEWAY,
        phase=f"{review_phase.value.lower()}_review",
        review_phase=review_phase,
    )


def _macro_review_phase_for_state(state: MMISGlobalState) -> MacroReviewPhase:
    phase_by_agent = {
        "agent_3": MacroReviewPhase.FUTURE_STATE,
        "agent_4": MacroReviewPhase.ARCHITECTURE,
        "agent_5": MacroReviewPhase.IMPLEMENTATION,
    }
    for event in reversed(state.pipeline_run_history):
        if event.status == "COMPLETED" and event.node_name in phase_by_agent:
            return phase_by_agent[event.node_name]
    if state.current_review_phase is not None:
        return state.current_review_phase
    return MacroReviewPhase.FUTURE_STATE


def _append_run_event(
    state: MMISGlobalState,
    node_name: str,
    status: str,
    trigger: str = "orchestrator",
) -> None:
    state.pipeline_run_history.append(
        PipelineRunEvent(
            node_name=node_name,
            status=status,
            timestamp=_utc_now(),
            trigger=trigger,
        ),
    )

def _persist_state_snapshot(state: MMISGlobalState) -> None:
    from app.Agents.orchestrator.persistence import save_state

    save_state(state)


def _changed_artifact_ref_keys(
    before: dict[str, str | None],
    after: dict[str, str | None],
) -> list[str]:
    return [
        key
        for key, value in after.items()
        if value and value != before.get(key)
    ]


def _open_question_count(state: MMISGlobalState) -> int:
    return sum(
        1
        for question in state.open_questions
        if getattr(question.status, "value", question.status) == "OPEN"
    )


def _redact_source_credentials(state: MMISGlobalState) -> None:
    from app.Agents.orchestrator.persistence import redact_source_credentials

    redact_source_credentials(state.target_config)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
