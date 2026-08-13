"""OpenAI-backed sub-agent helpers for BA worker nodes."""

from __future__ import annotations

import json
from collections import Counter
from typing import TypeVar

from pydantic import BaseModel, Field

from ..kb.rag import RetrievedContext, format_contexts
from ..schemas.inputs import AgentInputBundle
from ..schemas.outputs import (
    PatternClassificationOutput,
    RecommendationSignal,
)
from ..settings import BusinessAnalysisAgentSettings


T = TypeVar("T", bound=BaseModel)


class LLMRefinementError(Exception):
    """Raised when an LLM-backed refinement fails."""


class LLMTokenLimitRefinementError(LLMRefinementError):
    """Raised when an LLM refinement response is truncated by token limits."""


class _PatternClassifierSummaryRefinement(BaseModel):
    """Small LLM refinement contract for large Pattern Classifier outputs."""

    archetype_summary: str
    high_effort_step_ids: list[str] = Field(default_factory=list)
    recommendations: list[RecommendationSignal] = Field(default_factory=list)


class StructuredOpenAISubAgent:
    """Structured-output OpenAI sub-agent with deterministic fallback upstream."""

    def __init__(self, settings: BusinessAnalysisAgentSettings) -> None:
        self._settings = settings
        self._llm = None
        if settings.llm_available:
            from langchain_openai import ChatOpenAI

            self._llm = ChatOpenAI(
                model=settings.model,
                temperature=settings.temperature,
                api_key=settings.openai_api_key.get_secret_value() if settings.openai_api_key else None,
            )

    @property
    def enabled(self) -> bool:
        return self._llm is not None

    def refine(
        self,
        *,
        node_name: str,
        output_model: type[T],
        draft: T,
        input_bundle: AgentInputBundle,
        rag_contexts: list[RetrievedContext],
        instruction: str,
    ) -> T:
        """Ask an LLM sub-agent to improve a deterministic structured draft."""

        if self._llm is None:
            return draft

        if node_name == "Pattern Classifier" and isinstance(draft, PatternClassificationOutput):
            return self._refine_pattern_classifier_summary(
                draft=draft,
                input_bundle=input_bundle,
                rag_contexts=rag_contexts,
                instruction=instruction,
            )  # type: ignore[return-value]

        structured_llm = self._llm.with_structured_output(output_model, method="function_calling")
        prompt = _build_prompt(
            node_name=node_name,
            instruction=instruction,
            input_bundle=input_bundle,
            rag_contexts=rag_contexts,
            draft=draft,
        )
        try:
            result = structured_llm.invoke(prompt)
            if isinstance(result, output_model):
                return result
            return output_model.model_validate(result)
        except Exception as exc:
            if _is_token_limit_error(exc):
                raise LLMTokenLimitRefinementError(
                    f"{node_name} LLM refinement hit token limit: {exc}"
                ) from exc
            raise LLMRefinementError(f"{node_name} LLM refinement failed: {exc}") from exc

    def _refine_pattern_classifier_summary(
        self,
        *,
        draft: PatternClassificationOutput,
        input_bundle: AgentInputBundle,
        rag_contexts: list[RetrievedContext],
        instruction: str,
    ) -> PatternClassificationOutput:
        """Refine Pattern Classifier summary fields without re-emitting all rows."""

        assert self._llm is not None
        structured_llm = self._llm.with_structured_output(
            _PatternClassifierSummaryRefinement,
            method="function_calling",
        )
        prompt = _build_pattern_classifier_summary_prompt(
            instruction=instruction,
            input_bundle=input_bundle,
            rag_contexts=rag_contexts,
            draft=draft,
        )
        try:
            result = structured_llm.invoke(prompt)
            if not isinstance(result, _PatternClassifierSummaryRefinement):
                result = _PatternClassifierSummaryRefinement.model_validate(result)
        except Exception as exc:
            if _is_token_limit_error(exc):
                raise LLMTokenLimitRefinementError(
                    f"Pattern Classifier LLM refinement hit token limit: {exc}"
                ) from exc
            raise LLMRefinementError(f"Pattern Classifier LLM refinement failed: {exc}") from exc

        valid_step_ids = {item.step_id for item in draft.classifications}
        refined_high_effort = [
            step_id for step_id in result.high_effort_step_ids if step_id in valid_step_ids
        ]
        return draft.model_copy(
            update={
                "archetype_summary": result.archetype_summary or draft.archetype_summary,
                "high_effort_step_ids": refined_high_effort or draft.high_effort_step_ids,
                "recommendations": result.recommendations[:5] or draft.recommendations,
            }
        )


def _build_prompt(
    *,
    node_name: str,
    instruction: str,
    input_bundle: AgentInputBundle,
    rag_contexts: list[RetrievedContext],
    draft: BaseModel,
) -> str:
    report = input_bundle.legacy_analysis_report
    step_summary = "\n".join(
        f"- {step.step_id}: {step.description} | op={step.operation_type.value} | confidence={step.evidence.confidence.value}"
        for step in report.transformation_steps
    )
    return f"""
You are the {node_name} sub-agent in a Business Analysis & Future-State migration system.

Follow these hard rules:
- Return only the requested structured schema.
- Preserve evidence_refs from the draft unless you add stronger evidence.
- Do not invent deployable architecture, IAM, VPC, Terraform, rollback, or topology.
- Rank and recommend, but leave final architecture selection to the Architecture Agent.
- Mark blocking_decision_required=true when SME, Privacy, Architecture Owner, or FinOps input is needed.

Task:
{instruction}

Pipeline:
- pipeline_id: {report.pipeline_id}
- report_id: {report.report_id}
- target_config: {input_bundle.target_config}

Transformation summary:
{step_summary}

Reference KB / RAG context:
{format_contexts(rag_contexts)}

Structured draft to refine:
{draft.model_dump_json(indent=2)}
""".strip()


def _build_pattern_classifier_summary_prompt(
    *,
    instruction: str,
    input_bundle: AgentInputBundle,
    rag_contexts: list[RetrievedContext],
    draft: PatternClassificationOutput,
) -> str:
    report = input_bundle.legacy_analysis_report
    operation_counts = Counter(str(item.legacy_operation.value) for item in draft.classifications)
    effort_counts = Counter(item.estimated_effort for item in draft.classifications)
    anti_pattern_counts = Counter(
        pattern
        for item in draft.classifications
        for pattern in item.anti_patterns
    )
    blocking_count = sum(1 for item in draft.classifications if item.blocking_decision_required)
    evidence_refs = list(
        dict.fromkeys(
            ref
            for item in draft.classifications
            for ref in item.evidence_refs
            if ref
        )
    )[:30]
    review_examples = [
        {
            "step_id": item.step_id,
            "legacy_operation": str(item.legacy_operation.value),
            "estimated_effort": item.estimated_effort,
            "anti_patterns": item.anti_patterns[:5],
            "target_primitive": item.target_primitive,
            "blocking_decision_required": item.blocking_decision_required,
            "evidence_refs": item.evidence_refs[:3],
        }
        for item in draft.classifications
        if item.anti_patterns or item.blocking_decision_required or item.estimated_effort in {"L", "XL"}
    ][:60]
    summary_payload = {
        "pipeline_id": report.pipeline_id,
        "report_id": report.report_id,
        "target_config": input_bundle.target_config,
        "classification_count": len(draft.classifications),
        "operation_counts": dict(operation_counts),
        "effort_counts": dict(effort_counts),
        "anti_pattern_counts": dict(anti_pattern_counts),
        "blocking_decision_count": blocking_count,
        "top_evidence_refs": evidence_refs,
        "review_examples": review_examples,
        "deterministic_summary": draft.archetype_summary,
        "deterministic_high_effort_step_ids": draft.high_effort_step_ids[:100],
        "deterministic_recommendations": [
            item.model_dump(mode="json") for item in draft.recommendations[:5]
        ],
    }
    return f"""
You are the Pattern Classifier sub-agent in a Business Analysis & Future-State migration system.

Task:
{instruction}

Important constraints:
- Do not return per-step classifications. They are already deterministic and will be preserved.
- Refine only the summary, high-effort ids, and at most five high-signal recommendations.
- Do not invent deployable architecture, IAM, VPC, Terraform, rollback, or topology.
- Use blocking_decision_required=true only for genuine SME/Architecture/FinOps decisions.
- Keep the response compact enough for structured function-call parsing.

Compact deterministic Pattern Classifier payload:
{json.dumps(summary_payload, indent=2)}

Reference KB / RAG context:
{format_contexts(rag_contexts)}
""".strip()


def _is_token_limit_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return any(
        marker in message
        for marker in (
            "length limit",
            "completion_tokens",
            "max_tokens",
            "maximum context",
            "context length",
            "token limit",
            "truncated",
        )
    )