"""Quiz router — get questions & submit answers to unlock practice."""

import json
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import APIRouter, Depends, HTTPException

from app.config import settings
from app.database import get_session
from app.models import (
    Quiz,
    QuizAttempt,
    Topic,
    UserProgress,
    TheoryStatus,
)
from app.schemas import (
    QuizQuestionOut,
    QuizResponse,
    QuizSubmitRequest,
    QuizSubmitResponse,
)
from app.services.progress import complete_theory, unlock_practice

router = APIRouter(prefix="/api/v1", tags=["quiz"])


@router.get("/topics/{slug}/quiz", response_model=QuizResponse)
async def get_quiz(slug: str, session: AsyncSession = Depends(get_session)):
    """Return quiz questions for a topic.

    Available only when theory_status is UNLOCKED (studying) or COMPLETED (retake).
    """
    topic = (
        await session.execute(select(Topic).where(Topic.slug == slug))
    ).scalar_one_or_none()

    if topic is None:
        raise HTTPException(status_code=404, detail=f"Topic '{slug}' not found.")

    progress = (
        await session.execute(
            select(UserProgress).where(UserProgress.topic_id == topic.id)
        )
    ).scalar_one_or_none()

    if progress is None or progress.theory_status == TheoryStatus.LOCKED:
        raise HTTPException(
            status_code=403,
            detail=f"Topic '{slug}' is locked. Complete the previous topic first.",
        )

    quizzes = (
        await session.execute(
            select(Quiz).where(Quiz.topic_id == topic.id).order_by(Quiz.id)
        )
    ).scalars().all()

    if not quizzes:
        raise HTTPException(
            status_code=404,
            detail=f"No quiz questions found for topic '{slug}'.",
        )

    questions = []
    for q in quizzes:
        questions.append(
            QuizQuestionOut(
                question_id=q.id,
                question_text=q.question_text,
                options=q.options_json,  # field_validator handles parsing
                explanation=None,  # don't reveal until after submit
            )
        )

    return QuizResponse(topic_slug=slug, questions=questions)


@router.post("/topics/{slug}/quiz/submit", response_model=QuizSubmitResponse)
async def submit_quiz(
    slug: str,
    body: QuizSubmitRequest,
    session: AsyncSession = Depends(get_session),
):
    """Grade quiz and unlock practice if score >= threshold."""
    topic = (
        await session.execute(select(Topic).where(Topic.slug == slug))
    ).scalar_one_or_none()

    if topic is None:
        raise HTTPException(status_code=404, detail=f"Topic '{slug}' not found.")

    progress = (
        await session.execute(
            select(UserProgress).where(UserProgress.topic_id == topic.id)
        )
    ).scalar_one_or_none()

    if progress is None or progress.theory_status == TheoryStatus.LOCKED:
        raise HTTPException(status_code=403, detail="Topic is locked.")

    # Load questions to grade
    quiz_ids = [a.question_id for a in body.answers]
    quizzes = (
        await session.execute(select(Quiz).where(Quiz.id.in_(quiz_ids)))
    ).scalars().all()

    quiz_map = {q.id: q for q in quizzes}

    score = 0
    details = []
    for answer in body.answers:
        q = quiz_map.get(answer.question_id)
        if q is None:
            continue
        correct = answer.selected_index == q.correct_option_index
        if correct:
            score += 1
        details.append(
            {
                "question_id": q.id,
                "correct": correct,
                "correct_index": q.correct_option_index,
                "selected_index": answer.selected_index,
                "explanation": q.explanation,
            }
        )

    total = len(quiz_map)
    passed = total > 0 and (score / total) >= settings.QUIZ_PASS_THRESHOLD

    # Record attempt
    attempt = QuizAttempt(
        topic_id=topic.id,
        score=score,
        total_questions=total,
        passed=passed,
        answers_json=json.dumps(details),
    )
    session.add(attempt)
    await session.commit()

    unlocked = False
    if passed:
        # Transition: theory → COMPLETED, then practice → UNLOCKED
        await complete_theory(session, topic.id)
        unlocked = await unlock_practice(session, topic.id)

    msg = (
        f"Passed! Practice for '{topic.name}' is now unlocked."
        if passed
        else f"Score {score}/{total}. You need {settings.QUIZ_PASS_THRESHOLD:.0%} to pass. Try again!"
    )

    return QuizSubmitResponse(
        passed=passed,
        score=score,
        total=total,
        unlocked_practice=unlocked,
        message=msg,
        details=details,
    )
