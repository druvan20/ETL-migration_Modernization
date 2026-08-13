# filename: schemas/approval_gate.py

"""Approval gate schema — populated by the orchestrator, never by Agent 2.

Agent 2 only initialises the structure to PENDING; downstream orchestrator
writes the rest of the fields. We model it here so the Migration Context is
typed end-to-end.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class ApprovalStatus(str, Enum):
    PENDING = "PENDING"
    CHANGES_REQUESTED = "CHANGES_REQUESTED"
    PASSED = "PASSED"


class ReviewComment(BaseModel):
    issue_id: str
    affected_section: str
    affected_component: str
    description: str
    priority: str = "MEDIUM"
    resolved: bool = False


class ApprovedVersion(BaseModel):
    technical_spec: str | None = None
    functional_spec: str | None = None


class LowConfidenceReview(BaseModel):
    flag_id: str
    reviewer_decision: str = "ESCALATED"
    reviewer_correction: str | None = None
    reviewer_note: str | None = None


class OpenQuestionReview(BaseModel):
    question_id: str
    reviewer_decision: str = "ACKNOWLEDGED"
    reviewer_resolution: str | None = None
    reviewer_note: str | None = None


class ApprovalGate(BaseModel):
    approval_status: ApprovalStatus = ApprovalStatus.PENDING
    review_rounds: int = 0
    approved_by: str | None = None
    approved_timestamp: datetime | None = None
    approved_version: ApprovedVersion = Field(default_factory=ApprovedVersion)
    review_comments: list[ReviewComment] = Field(default_factory=list)
    low_confidence_items_reviewed: list[LowConfidenceReview] = Field(default_factory=list)
    open_questions_reviewed: list[OpenQuestionReview] = Field(default_factory=list)
    notes: str | None = None
