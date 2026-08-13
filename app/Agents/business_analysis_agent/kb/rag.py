"""Robust local RAG retrieval for the Business Analysis & Future-State Agent."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Iterable

from pydantic import BaseModel, ConfigDict, Field

from .documents import LOCAL_KB_DOCUMENTS, KnowledgeCategory, KnowledgeDocument


DEFAULT_MIN_SCORE = 0.035


class RetrievedContext(BaseModel):
    """A knowledge-base hit returned to planner/worker agents."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str
    category: KnowledgeCategory
    title: str
    body: str
    score: float = Field(ge=0)
    lexical_score: float = Field(default=0, ge=0)
    tag_score: float = Field(default=0, ge=0)
    priority_boost: float = Field(default=0, ge=0)
    retrieval_reason: str
    tags: list[str] = Field(default_factory=list)
    source: str
    version: str


class RetrievalDiagnostics(BaseModel):
    """Audit metadata for a retrieval call."""

    model_config = ConfigDict(extra="forbid")

    query: str
    categories: list[str] = Field(default_factory=list)
    top_k: int
    min_score: float
    raw_candidates: int
    returned: int
    fallback_used: bool
    fallback_reason: str | None = None


class RetrievalResult(BaseModel):
    """Contexts plus diagnostics."""

    model_config = ConfigDict(extra="forbid")

    contexts: list[RetrievedContext]
    diagnostics: RetrievalDiagnostics


class LocalRAGIndex:
    """
    Dependency-light hybrid retriever over local KB documents.

    It combines TF-IDF cosine, exact tag overlap, and document priority. If the
    query is weak or sparse, it falls back to the highest-priority docs in the
    requested category so every RAG-backed node still receives vetted context.
    """

    def __init__(self, documents: Iterable[KnowledgeDocument] | None = None) -> None:
        self._documents = list(documents or LOCAL_KB_DOCUMENTS)
        self._doc_terms = [_term_counts(_text_for_doc(doc)) for doc in self._documents]
        self._idf = self._build_idf(self._doc_terms)

    def retrieve(
        self,
        query: str,
        *,
        categories: set[KnowledgeCategory] | None = None,
        top_k: int = 4,
        min_score: float = DEFAULT_MIN_SCORE,
    ) -> list[RetrievedContext]:
        """Return the top local RAG contexts for a query."""

        return self.retrieve_with_diagnostics(
            query,
            categories=categories,
            top_k=top_k,
            min_score=min_score,
        ).contexts

    def retrieve_with_diagnostics(
        self,
        query: str,
        *,
        categories: set[KnowledgeCategory] | None = None,
        top_k: int = 4,
        min_score: float = DEFAULT_MIN_SCORE,
    ) -> RetrievalResult:
        """Return contexts and audit diagnostics for a query."""

        query_terms = _term_counts(query)
        candidates = [
            (document, doc_terms)
            for document, doc_terms in zip(self._documents, self._doc_terms)
            if not categories or document.category in categories
        ]
        scored: list[RetrievedContext] = []
        for document, doc_terms in candidates:
            lexical_score = _cosine(query_terms, doc_terms, self._idf)
            tag_score = _tag_overlap(query_terms, document.tags)
            priority_boost = document.priority / 100
            score = round((0.72 * lexical_score) + (0.23 * tag_score) + (0.05 * priority_boost), 4)
            if score >= min_score:
                scored.append(_to_context(document, score, lexical_score, tag_score, priority_boost, "hybrid_score"))

        scored.sort(key=lambda item: (item.score, item.priority_boost), reverse=True)
        fallback_used = False
        fallback_reason = None
        if not scored:
            fallback_used = True
            fallback_reason = "No candidate met min_score; using highest-priority category documents."
            fallback_docs = sorted(
                candidates,
                key=lambda item: (item[0].priority, len(set(query_terms) & set(item[0].tags))),
                reverse=True,
            )
            scored = [
                _to_context(
                    document,
                    score=round(document.priority / 100, 4),
                    lexical_score=0,
                    tag_score=_tag_overlap(query_terms, document.tags),
                    priority_boost=document.priority / 100,
                    reason="category_priority_fallback",
                )
                for document, _ in fallback_docs[:top_k]
            ]

        contexts = _dedupe_contexts(scored)[:top_k]
        return RetrievalResult(
            contexts=contexts,
            diagnostics=RetrievalDiagnostics(
                query=query,
                categories=sorted(categories or []),
                top_k=top_k,
                min_score=min_score,
                raw_candidates=len(candidates),
                returned=len(contexts),
                fallback_used=fallback_used,
                fallback_reason=fallback_reason,
            ),
        )

    @staticmethod
    def _build_idf(term_sets: list[Counter[str]]) -> dict[str, float]:
        document_count = len(term_sets)
        document_frequency: Counter[str] = Counter()
        for terms in term_sets:
            document_frequency.update(terms.keys())
        return {
            term: math.log((1 + document_count) / (1 + frequency)) + 1
            for term, frequency in document_frequency.items()
        }


def format_contexts(contexts: list[RetrievedContext]) -> str:
    """Render retrieved docs as compact prompt context."""

    if not contexts:
        return "No reference KB context retrieved."
    return "\n".join(
        f"[{ctx.doc_id} | {ctx.category} | score={ctx.score} | reason={ctx.retrieval_reason}] {ctx.title}: {ctx.body}"
        for ctx in contexts
    )


def _to_context(
    document: KnowledgeDocument,
    score: float,
    lexical_score: float,
    tag_score: float,
    priority_boost: float,
    reason: str,
) -> RetrievedContext:
    return RetrievedContext(
        doc_id=document.doc_id,
        category=document.category,
        title=document.title,
        body=document.body,
        score=score,
        lexical_score=round(lexical_score, 4),
        tag_score=round(tag_score, 4),
        priority_boost=round(priority_boost, 4),
        retrieval_reason=reason,
        tags=document.tags,
        source=document.source,
        version=document.version,
    )


def _text_for_doc(document: KnowledgeDocument) -> str:
    return " ".join([document.title, document.body, " ".join(document.tags), document.category])


def _term_counts(text: str) -> Counter[str]:
    return Counter(re.findall(r"[a-zA-Z0-9_]+", text.lower()))


def _cosine(left: Counter[str], right: Counter[str], idf: dict[str, float]) -> float:
    terms = set(left) | set(right)
    left_norm = math.sqrt(sum((left[t] * idf.get(t, 1.0)) ** 2 for t in terms))
    right_norm = math.sqrt(sum((right[t] * idf.get(t, 1.0)) ** 2 for t in terms))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    dot = sum(left[t] * right[t] * (idf.get(t, 1.0) ** 2) for t in terms)
    return dot / (left_norm * right_norm)


def _tag_overlap(query_terms: Counter[str], tags: list[str]) -> float:
    if not tags:
        return 0.0
    query = set(query_terms)
    return len(query & set(tags)) / len(tags)


def _dedupe_contexts(contexts: list[RetrievedContext]) -> list[RetrievedContext]:
    seen: set[str] = set()
    deduped: list[RetrievedContext] = []
    for context in contexts:
        if context.doc_id in seen:
            continue
        seen.add(context.doc_id)
        deduped.append(context)
    return deduped

