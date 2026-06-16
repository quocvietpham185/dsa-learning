"""Dashboard router — aggregated stats, weakness detection, spaced repetition."""

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import APIRouter, Depends

from app.database import get_session
from app.models import (
    QuizAttempt,
    SpacedRepetitionCard,
    Topic,
    UserProgress,
    TheoryStatus,
    PracticeStatus,
)
from app.schemas import (
    DashboardResponse,
    DueCard,
    DueCardsResponse,
    ReviewRequest,
    ReviewResponse,
    WeakTopic,
)

router = APIRouter(prefix="/api/v1", tags=["dashboard"])


@router.get("/dashboard/stats", response_model=DashboardResponse)
async def get_dashboard(session: AsyncSession = Depends(get_session)):
    """Return learning health overview with weakness detection."""
    # Total topics
    total = (await session.execute(select(func.count(Topic.id)))).scalar_one()

    # Completed topics (both theory and practice done)
    completed = (
        await session.execute(
            select(func.count()).where(
                UserProgress.theory_status == TheoryStatus.COMPLETED,
                UserProgress.practice_status == PracticeStatus.COMPLETED,
            )
        )
    ).scalar_one()

    # Current topic: first topic where theory is UNLOCKED (actively studying)
    current_result = (
        await session.execute(
            select(Topic)
            .join(UserProgress, UserProgress.topic_id == Topic.id)
            .where(UserProgress.theory_status.in_([TheoryStatus.UNLOCKED]))
            .order_by(Topic.sequence_order)
            .limit(1)
        )
    ).scalar_one_or_none()

    # If no topic with UNLOCKED theory, check for UNLOCKED practice
    if current_result is None:
        current_result = (
            await session.execute(
                select(Topic)
                .join(UserProgress, UserProgress.topic_id == Topic.id)
                .where(UserProgress.practice_status == PracticeStatus.UNLOCKED)
                .order_by(Topic.sequence_order)
                .limit(1)
            )
        ).scalar_one_or_none()

    # Weakness detection: topics with failed quiz attempts
    weak_topics = []

    # Find topics where user failed quiz >= 2 times
    fail_counts = (
        await session.execute(
            select(QuizAttempt.topic_id, func.count().label("fails"))
            .where(QuizAttempt.passed == False)  # noqa: E712
            .group_by(QuizAttempt.topic_id)
            .having(func.count() >= 2)
        )
    ).all()

    for topic_id, fail_count in fail_counts:
        topic = (
            await session.execute(select(Topic).where(Topic.id == topic_id))
        ).scalar_one()
        weak_topics.append(
            WeakTopic(
                topic_slug=topic.slug,
                topic_name=topic.name,
                reason=f"Failed quiz {fail_count} times — review theory.",
            )
        )

    # Spaced repetition due count
    now = datetime.now(timezone.utc)
    sr_due = (
        await session.execute(
            select(func.count()).where(SpacedRepetitionCard.next_review_at <= now)
        )
    ).scalar_one()

    return DashboardResponse(
        total_topics=total,
        completed_topics=completed,
        current_topic=current_result.slug if current_result else None,
        weak_topics=weak_topics,
        spaced_repetition_due_count=sr_due,
    )


# ---------------------------------------------------------------------------
# Spaced Repetition endpoints
# ---------------------------------------------------------------------------

@router.get("/spaced-repetition/due", response_model=DueCardsResponse)
async def get_due_cards(session: AsyncSession = Depends(get_session)):
    """Return all cards due for review right now."""
    now = datetime.now(timezone.utc)

    cards = (
        await session.execute(
            select(SpacedRepetitionCard)
            .where(SpacedRepetitionCard.next_review_at <= now)
            .order_by(SpacedRepetitionCard.next_review_at)
        )
    ).scalars().all()

    due_cards = []
    for card in cards:
        # Resolve the reference slug
        if card.card_type.value == "THEORY":
            ref = (
                await session.execute(
                    select(Topic).where(Topic.id == card.reference_id)
                )
            ).scalar_one_or_none()
            slug = ref.slug if ref else "unknown"
            title = f"Review: {ref.name} Theory" if ref else "Unknown"
        else:
            from app.models import PracticeProblem

            ref = (
                await session.execute(
                    select(PracticeProblem).where(PracticeProblem.id == card.reference_id)
                )
            ).scalar_one_or_none()
            slug = ref.slug if ref else "unknown"
            title = f"Review: {ref.title}" if ref else "Unknown"

        due_cards.append(
            DueCard(
                card_id=card.id,
                card_type=card.card_type.value,
                reference_slug=slug,
                title=title,
                next_review_at=card.next_review_at,
            )
        )

    return DueCardsResponse(due_cards=due_cards)


@router.post("/spaced-repetition/review", response_model=ReviewResponse)
async def review_card(
    body: ReviewRequest,
    session: AsyncSession = Depends(get_session),
):
    """Apply SM-2 algorithm to update card intervals.

    quality_score: 0-5 (0=complete blackout, 5=perfect recall)
    """
    card = (
        await session.execute(
            select(SpacedRepetitionCard).where(SpacedRepetitionCard.id == body.card_id)
        )
    ).scalar_one_or_none()

    if card is None:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Card not found.")

    q = max(0, min(5, body.quality_score))  # clamp to 0-5

    # SM-2 Algorithm
    if q >= 3:
        # Successful recall
        if card.repetitions == 0:
            card.interval_days = 1
        elif card.repetitions == 1:
            card.interval_days = 6
        else:
            card.interval_days = round(card.interval_days * card.ease_factor)
        card.repetitions += 1
    else:
        # Failed recall — reset
        card.repetitions = 0
        card.interval_days = 1

    # Update ease factor (never below 1.3)
    card.ease_factor = max(
        1.3,
        card.ease_factor + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)),
    )

    now = datetime.now(timezone.utc)
    card.last_reviewed_at = now
    from datetime import timedelta

    card.next_review_at = now + timedelta(days=card.interval_days)

    session.add(card)
    await session.commit()

    return ReviewResponse(
        new_interval_days=card.interval_days,
        new_ease_factor=round(card.ease_factor, 2),
        next_review_at=card.next_review_at,
    )
