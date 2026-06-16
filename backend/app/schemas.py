"""Pydantic schemas for API request / response serialization."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, field_validator

from app.models import Difficulty, Platform, TheoryStatus, PracticeStatus


# ---------------------------------------------------------------------------
# Roadmap
# ---------------------------------------------------------------------------

class TopicRoadmapItem(BaseModel):
    topic_slug: str
    name: str
    sequence_order: int
    theory_status: TheoryStatus
    practice_status: PracticeStatus


class RoadmapResponse(BaseModel):
    roadmap: list[TopicRoadmapItem]


# ---------------------------------------------------------------------------
# Theory
# ---------------------------------------------------------------------------

class TheoryResponse(BaseModel):
    topic_slug: str
    name: str
    theory_status: TheoryStatus
    content_markdown: str
    visual_example: Optional[Any] = None  # parsed JSON object


# ---------------------------------------------------------------------------
# Quiz
# ---------------------------------------------------------------------------

class QuizQuestionOut(BaseModel):
    question_id: int
    question_text: str
    options: list[str]
    explanation: Optional[str] = None

    @field_validator("options", mode="before")
    @classmethod
    def parse_options(cls, v: Any) -> list[str]:
        if isinstance(v, str):
            return json.loads(v)
        return v


class QuizResponse(BaseModel):
    topic_slug: str
    questions: list[QuizQuestionOut]


class QuizAnswerIn(BaseModel):
    question_id: int
    selected_index: int


class QuizSubmitRequest(BaseModel):
    answers: list[QuizAnswerIn]


class QuizSubmitResponse(BaseModel):
    passed: bool
    score: int
    total: int
    unlocked_practice: bool
    message: str
    details: Optional[list[dict]] = None  # per-question feedback


# ---------------------------------------------------------------------------
# Practice (Extension endpoints)
# ---------------------------------------------------------------------------

class PracticeCheckResponse(BaseModel):
    problem_slug: str
    topic_slug: str
    topic_name: str
    is_unlocked: bool
    has_solved_before: bool
    recall_theory_markdown: Optional[str] = None


class PracticeSessionRequest(BaseModel):
    problem_slug: str
    status: str  # ATTEMPTING | SOLVED | FAILED
    submitted_code: Optional[str] = None
    language: str = "python"
    time_spent_seconds: Optional[int] = None


class PracticeSessionResponse(BaseModel):
    session_id: int
    topic_slug: str
    topic_completed: bool
    next_topic_unlocked_slug: Optional[str] = None


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

class WeakTopic(BaseModel):
    topic_slug: str
    topic_name: str
    reason: str


class DashboardResponse(BaseModel):
    total_topics: int
    completed_topics: int
    current_topic: Optional[str] = None
    weak_topics: list[WeakTopic]
    spaced_repetition_due_count: int


# ---------------------------------------------------------------------------
# Spaced Repetition
# ---------------------------------------------------------------------------

class DueCard(BaseModel):
    card_id: int
    card_type: str
    reference_slug: str
    title: str
    next_review_at: datetime


class DueCardsResponse(BaseModel):
    due_cards: list[DueCard]


class ReviewRequest(BaseModel):
    card_id: int
    quality_score: int  # 0-5 SM-2 scale


class ReviewResponse(BaseModel):
    new_interval_days: int
    new_ease_factor: float
    next_review_at: datetime


# ---------------------------------------------------------------------------
# AI Endpoints
# ---------------------------------------------------------------------------

class ExplainRequest(BaseModel):
    problem_slug: str
    submitted_code: str
    status: str


class ExplainResponse(BaseModel):
    explanation_markdown: str
    time_complexity: str
    space_complexity: str
    cache_hit: bool


class VisualizeRequest(BaseModel):
    problem_slug: str
    submitted_code: str
    test_case_input: str


class VisualizeResponse(BaseModel):
    data_structure_type: str
    steps: list[dict]


# ---------------------------------------------------------------------------
# Error
# ---------------------------------------------------------------------------

class ErrorResponse(BaseModel):
    error: str
    message: str
    retry_after_seconds: Optional[int] = None

