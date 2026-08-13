"""
Centralized Phoenix observability for the ETL Migration Intelligence System.

Single source of truth for all tracing setup. Agents only need to import:
    from app.observability import agent_span, set_span_attributes

Init/shutdown is handled once in app/main.py (FastAPI lifespan).
"""
from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from typing import Any, Iterator, Optional

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode, Tracer

log = logging.getLogger(__name__)

_initialized: bool = False
_tracer_provider: Any = None
_TRACER_NAME = "etl-migration-system"


def _is_enabled() -> bool:
    return os.getenv("PHOENIX_ENABLED", "true").lower() == "true"


def init_tracing(
    project_name: Optional[str] = None,
    endpoint: Optional[str] = None,
) -> None:
    """
    Initialize Phoenix tracing exactly once. Safe to call multiple times.
    Failures are logged but never raise — tracing must never crash the app.
    """
    global _initialized, _tracer_provider
    if _initialized or not _is_enabled():
        return

    try:
        from phoenix.otel import register
        from openinference.instrumentation.langchain import LangChainInstrumentor
        from openinference.instrumentation.openai import OpenAIInstrumentor

        _tracer_provider = register(
            project_name=project_name or os.getenv("PHOENIX_PROJECT_NAME", "etl-migration"),
            endpoint=endpoint or os.getenv("PHOENIX_ENDPOINT", "http://localhost:6006/v1/traces"),
            protocol="http/protobuf",
            auto_instrument=False,
            set_global_tracer_provider=True,
        )

        LangChainInstrumentor().instrument(tracer_provider=_tracer_provider)
        OpenAIInstrumentor().instrument(tracer_provider=_tracer_provider)

        _initialized = True
        log.info(
            "Phoenix tracing initialized | project=%s endpoint=%s env=%s",
            os.getenv("PHOENIX_PROJECT_NAME"),
            os.getenv("PHOENIX_ENDPOINT"),
            os.getenv("DEPLOYMENT_ENV", "dev"),
        )
    except TypeError:
        # Older Phoenix versions don't accept set_global_tracer_provider — retry without it.
        try:
            from phoenix.otel import register
            from openinference.instrumentation.langchain import LangChainInstrumentor
            from openinference.instrumentation.openai import OpenAIInstrumentor

            _tracer_provider = register(
                project_name=project_name or os.getenv("PHOENIX_PROJECT_NAME", "etl-migration"),
                endpoint=endpoint or os.getenv("PHOENIX_ENDPOINT", "http://localhost:6006/v1/traces"),
                protocol="http/protobuf",
                auto_instrument=False,
            )
            LangChainInstrumentor().instrument(tracer_provider=_tracer_provider)
            OpenAIInstrumentor().instrument(tracer_provider=_tracer_provider)
            _initialized = True
            log.info("Phoenix tracing initialized (legacy register signature)")
        except Exception as e:
            log.error("Failed to initialize Phoenix tracing: %s", e, exc_info=True)
    except Exception as e:
        log.error("Failed to initialize Phoenix tracing: %s", e, exc_info=True)


def shutdown_tracing() -> None:
    """Flush buffered spans and shut down the provider. Call on app exit."""
    global _tracer_provider, _initialized
    if _tracer_provider is None:
        return
    try:
        _tracer_provider.force_flush(timeout_millis=5000)
        _tracer_provider.shutdown()
        log.info("Phoenix tracing shut down cleanly")
    except Exception as e:
        log.error("Error shutting down tracing: %s", e)
    finally:
        _tracer_provider = None
        _initialized = False


def get_tracer(name: str = _TRACER_NAME) -> Tracer:
    """Low-level tracer access. Prefer agent_span() in agent code."""
    return trace.get_tracer(name)


@contextmanager
def agent_span(
    name: str,
    agent_name: Optional[str] = None,
    pipeline_id: Optional[str] = None,
    phase: Optional[str] = None,
    **extra_attrs: Any,
) -> Iterator[Span]:
    """
    Standard span wrapper for any agent operation.

    Attaches:
      - service.name / service.version / deployment.environment
      - agent.name / agent.pipeline_id / agent.phase
      - any extra kwargs as agent.<key>
      - automatic exception capture and ERROR status
    """
    tracer = get_tracer()
    with tracer.start_as_current_span(f"agent.{name}") as span:
        span.set_attribute("service.name", os.getenv("SERVICE_NAME", "etl-migration-system"))
        span.set_attribute("service.version", os.getenv("SERVICE_VERSION", "0.1.0"))
        span.set_attribute("deployment.environment", os.getenv("DEPLOYMENT_ENV", "dev"))

        if agent_name:
            span.set_attribute("agent.name", agent_name)
        if pipeline_id:
            span.set_attribute("agent.pipeline_id", pipeline_id)
        if phase:
            span.set_attribute("agent.phase", phase)
        for k, v in extra_attrs.items():
            if v is not None:
                span.set_attribute(f"agent.{k}", _coerce(v))

        try:
            yield span
            span.set_status(Status(StatusCode.OK))
        except Exception as e:
            span.record_exception(e)
            span.set_status(Status(StatusCode.ERROR, str(e)))
            raise


def set_span_attributes(**attrs: Any) -> None:
    """Add attributes to the currently active span from inside agent code."""
    span = trace.get_current_span()
    if span is None or not span.is_recording():
        return
    for k, v in attrs.items():
        if v is not None:
            span.set_attribute(k, _coerce(v))


def _coerce(value: Any) -> Any:
    """OTel only accepts str/bool/int/float/sequences — coerce anything else."""
    if isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, (list, tuple)) and all(isinstance(x, (str, bool, int, float)) for x in value):
        return value
    return str(value)
