"""Runtime dependencies for the BA LangGraph supervisor."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ..kb.rag import LocalRAGIndex, RetrievalResult, RetrievedContext
from ..settings import BusinessAnalysisAgentSettings, load_ba_settings
from ..sub_agents.llm_agents import StructuredOpenAISubAgent


class BusinessAnalysisRuntime(BaseModel):
    """Dependency container shared by graph nodes."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    settings: BusinessAnalysisAgentSettings
    rag_index: LocalRAGIndex
    llm_agent: StructuredOpenAISubAgent

    def retrieve(self, node_name: str, query: str, top_k: int = 4) -> list[RetrievedContext]:
        return self.retrieve_with_diagnostics(node_name, query, top_k=top_k).contexts

    def retrieve_with_diagnostics(self, node_name: str, query: str, top_k: int = 4) -> RetrievalResult:
        categories = None
        if node_name == "pattern_classifier":
            categories = {"anti_pattern", "historical_migration"}
        elif node_name == "target_option_mapper":
            categories = {"service_capability", "historical_migration"}
        elif node_name == "sizing_cost_estimator":
            categories = {"sizing_heuristic", "service_capability"}
        return self.rag_index.retrieve_with_diagnostics(query, categories=categories, top_k=top_k)


def make_runtime(settings: BusinessAnalysisAgentSettings | None = None) -> BusinessAnalysisRuntime:
    resolved = settings or load_ba_settings()
    return BusinessAnalysisRuntime(
        settings=resolved,
        rag_index=LocalRAGIndex(),
        llm_agent=StructuredOpenAISubAgent(resolved),
    )
