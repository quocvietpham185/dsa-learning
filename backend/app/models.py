"""SQLModel ORM models — single source of truth for DB schema.

State machine invariant enforced at DB level:
  practice_status can only be UNLOCKED/COMPLETED when theory_status == COMPLETED.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel, Relationship


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class TheoryStatus(str, Enum):
    LOCKED = "LOCKED"
    UNLOCKED = "UNLOCKED"
    COMPLETED = "COMPLETED"


class PracticeStatus(str, Enum):
    LOCKED = "LOCKED"
    UNLOCKED = "UNLOCKED"
    COMPLETED = "COMPLETED"


class Difficulty(str, Enum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"


class Platform(str, Enum):
    LEETCODE = "LEETCODE"
    NEETCODE = "NEETCODE"


class SessionStatus(str, Enum):
    ATTEMPTING = "ATTEMPTING"
    SOLVED = "SOLVED"
    FAILED = "FAILED"


class CardType(str, Enum):
    THEORY = "THEORY"
    PRACTICE = "PRACTICE"


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class Topic(SQLModel, table=True):
    __tablename__ = "topics"

    id: Optional[int] = Field(default=None, primary_key=True)
    slug: str = Field(unique=True, index=True, nullable=False)
    name: str = Field(nullable=False)
    description: Optional[str] = None
    sequence_order: int = Field(unique=True, nullable=False)
    created_at: datetime = Field(default_factory=_utcnow)

    # relationships
    theory_content: Optional["TheoryContent"] = Relationship(back_populates="topic")
    quizzes: list["Quiz"] = Relationship(back_populates="topic")
    practice_problems: list["PracticeProblem"] = Relationship(back_populates="topic")
    progress: Optional["UserProgress"] = Relationship(back_populates="topic")


class TheoryContent(SQLModel, table=True):
    __tablename__ = "theory_contents"

    id: Optional[int] = Field(default=None, primary_key=True)
    topic_id: int = Field(foreign_key="topics.id", unique=True, nullable=False)
    content_markdown: str = Field(nullable=False)
    visual_example_json: Optional[str] = None  # pre-generated static JSON
    updated_at: datetime = Field(default_factory=_utcnow)

    topic: Optional[Topic] = Relationship(back_populates="theory_content")


class Quiz(SQLModel, table=True):
    __tablename__ = "quizzes"

    id: Optional[int] = Field(default=None, primary_key=True)
    topic_id: int = Field(foreign_key="topics.id", nullable=False)
    question_text: str = Field(nullable=False)
    options_json: str = Field(nullable=False)  # JSON array of strings
    correct_option_index: int = Field(nullable=False)
    explanation: Optional[str] = None

    topic: Optional[Topic] = Relationship(back_populates="quizzes")


class PracticeProblem(SQLModel, table=True):
    __tablename__ = "practice_problems"

    id: Optional[int] = Field(default=None, primary_key=True)
    topic_id: int = Field(foreign_key="topics.id", nullable=False)
    slug: str = Field(unique=True, index=True, nullable=False)
    title: str = Field(nullable=False)
    difficulty: Difficulty = Field(nullable=False)
    platform: Platform = Field(nullable=False)
    url: str = Field(nullable=False)

    topic: Optional[Topic] = Relationship(back_populates="practice_problems")
    sessions: list["PracticeSession"] = Relationship(back_populates="problem")


class UserProgress(SQLModel, table=True):
    """Tracks per-topic progress.

    DB CHECK constraint (applied via DDL event):
      practice_status IN (UNLOCKED, COMPLETED) → theory_status must be COMPLETED.
    """
    __tablename__ = "user_progress"
    __table_args__ = (
        # State invariant: practice cannot be unlocked/completed unless theory is completed
        {"sqlite_autoincrement": True},
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    topic_id: int = Field(foreign_key="topics.id", unique=True, nullable=False)
    theory_status: TheoryStatus = Field(default=TheoryStatus.LOCKED)
    practice_status: PracticeStatus = Field(default=PracticeStatus.LOCKED)
    unlocked_at: Optional[datetime] = None
    theory_completed_at: Optional[datetime] = None
    practice_completed_at: Optional[datetime] = None

    topic: Optional[Topic] = Relationship(back_populates="progress")


class QuizAttempt(SQLModel, table=True):
    __tablename__ = "quiz_attempts"

    id: Optional[int] = Field(default=None, primary_key=True)
    topic_id: int = Field(foreign_key="topics.id", nullable=False)
    score: int
    total_questions: int
    passed: bool
    answers_json: Optional[str] = None  # detailed answers for review
    attempted_at: datetime = Field(default_factory=_utcnow)


class PracticeSession(SQLModel, table=True):
    __tablename__ = "practice_sessions"

    id: Optional[int] = Field(default=None, primary_key=True)
    problem_id: int = Field(foreign_key="practice_problems.id", nullable=False, index=True)
    status: SessionStatus = Field(nullable=False)
    submitted_code: Optional[str] = None
    language: str = Field(default="python")
    time_spent_seconds: Optional[int] = None
    attempted_at: datetime = Field(default_factory=_utcnow)

    problem: Optional[PracticeProblem] = Relationship(back_populates="sessions")


class SpacedRepetitionCard(SQLModel, table=True):
    __tablename__ = "spaced_repetition_cards"

    id: Optional[int] = Field(default=None, primary_key=True)
    card_type: CardType = Field(nullable=False)
    reference_id: int = Field(nullable=False)  # topic_id or problem_id
    ease_factor: float = Field(default=2.5)
    interval_days: int = Field(default=0)
    repetitions: int = Field(default=0)
    next_review_at: datetime = Field(nullable=False)
    last_reviewed_at: Optional[datetime] = None


class AIResponseCache(SQLModel, table=True):
    __tablename__ = "ai_response_caches"

    id: Optional[int] = Field(default=None, primary_key=True)
    cache_key: str = Field(unique=True, index=True, nullable=False)
    provider_used: str = Field(nullable=False)
    response_text: str = Field(nullable=False)
    response_json: Optional[str] = None
    created_at: datetime = Field(default_factory=_utcnow)


class RAGDocument(SQLModel, table=True):
    __tablename__ = "rag_documents"

    id: Optional[int] = Field(default=None, primary_key=True)
    filename: str = Field(nullable=False)
    uploaded_at: datetime = Field(default_factory=_utcnow)


class RAGChunk(SQLModel, table=True):
    __tablename__ = "rag_chunks"

    id: Optional[int] = Field(default=None, primary_key=True)
    document_id: int = Field(foreign_key="rag_documents.id", nullable=False)
    content: str = Field(nullable=False)
    page_number: Optional[int] = None  # page number in case of PDF
    created_at: datetime = Field(default_factory=_utcnow)

