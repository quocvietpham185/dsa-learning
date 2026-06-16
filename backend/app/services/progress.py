"""Progress state machine — enforces the learning flow invariants.

Business rules:
  1. Topic N theory is UNLOCKED only when Topic N-1 practice is COMPLETED
     (Topic 1 theory starts as UNLOCKED automatically).
  2. Practice is UNLOCKED only after quiz is passed (theory_status → COMPLETED).
  3. Practice is COMPLETED when ALL assigned problems have a SOLVED session.
  4. Completing practice on Topic N unlocks theory on Topic N+1.
"""

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    PracticeProblem,
    PracticeSession,
    PracticeStatus,
    SessionStatus,
    TheoryStatus,
    Topic,
    UserProgress,
)


async def ensure_progress_rows(session: AsyncSession) -> None:
    """Create UserProgress rows for any topics that don't have one yet."""
    topics = (await session.execute(select(Topic).order_by(Topic.sequence_order))).scalars().all()

    for topic in topics:
        existing = (
            await session.execute(
                select(UserProgress).where(UserProgress.topic_id == topic.id)
            )
        ).scalar_one_or_none()

        if existing is None:
            status = TheoryStatus.UNLOCKED if topic.sequence_order == 1 else TheoryStatus.LOCKED
            progress = UserProgress(
                topic_id=topic.id,
                theory_status=status,
                unlocked_at=datetime.now(timezone.utc) if status == TheoryStatus.UNLOCKED else None,
            )
            session.add(progress)

    await session.commit()


async def unlock_practice(session: AsyncSession, topic_id: int) -> bool:
    """Transition: theory COMPLETED → practice UNLOCKED.

    Returns True if the transition happened, False if already unlocked or invalid.
    """
    progress = (
        await session.execute(
            select(UserProgress).where(UserProgress.topic_id == topic_id)
        )
    ).scalar_one_or_none()

    if progress is None:
        return False

    # Guard: theory must be completed
    if progress.theory_status != TheoryStatus.COMPLETED:
        return False

    # Guard: practice must currently be locked
    if progress.practice_status != PracticeStatus.LOCKED:
        return False

    progress.practice_status = PracticeStatus.UNLOCKED
    session.add(progress)
    await session.commit()
    return True


async def complete_theory(session: AsyncSession, topic_id: int) -> bool:
    """Mark theory as COMPLETED (called after quiz is passed)."""
    progress = (
        await session.execute(
            select(UserProgress).where(UserProgress.topic_id == topic_id)
        )
    ).scalar_one_or_none()

    if progress is None:
        return False

    if progress.theory_status != TheoryStatus.UNLOCKED:
        return False

    progress.theory_status = TheoryStatus.COMPLETED
    progress.theory_completed_at = datetime.now(timezone.utc)
    session.add(progress)
    await session.commit()
    return True


async def check_and_complete_practice(
    session: AsyncSession, topic_id: int
) -> tuple[bool, str | None]:
    """Check if all problems in this topic are solved; if so, complete practice
    and unlock the next topic's theory.

    Returns (topic_completed, next_topic_slug_or_none).
    """
    progress = (
        await session.execute(
            select(UserProgress).where(UserProgress.topic_id == topic_id)
        )
    ).scalar_one_or_none()

    if progress is None or progress.practice_status != PracticeStatus.UNLOCKED:
        return False, None

    # Count total problems assigned to this topic
    total_problems = (
        await session.execute(
            select(func.count()).where(PracticeProblem.topic_id == topic_id)
        )
    ).scalar_one()

    if total_problems == 0:
        # No problems assigned — auto-complete practice
        return await _finalize_practice(session, progress, topic_id)

    # Count problems that have at least one SOLVED session
    solved_subq = (
        select(PracticeSession.problem_id)
        .join(PracticeProblem, PracticeProblem.id == PracticeSession.problem_id)
        .where(
            PracticeProblem.topic_id == topic_id,
            PracticeSession.status == SessionStatus.SOLVED,
        )
        .distinct()
    )
    solved_count = (
        await session.execute(select(func.count()).select_from(solved_subq.subquery()))
    ).scalar_one()

    if solved_count >= total_problems:
        return await _finalize_practice(session, progress, topic_id)

    return False, None


async def _finalize_practice(
    session: AsyncSession, progress: UserProgress, topic_id: int
) -> tuple[bool, str | None]:
    """Mark practice as completed and unlock next topic's theory."""
    progress.practice_status = PracticeStatus.COMPLETED
    progress.practice_completed_at = datetime.now(timezone.utc)
    session.add(progress)

    # Find current topic to get its sequence_order
    current_topic = (
        await session.execute(select(Topic).where(Topic.id == topic_id))
    ).scalar_one()

    # Find next topic by sequence_order
    next_topic = (
        await session.execute(
            select(Topic)
            .where(Topic.sequence_order == current_topic.sequence_order + 1)
        )
    ).scalar_one_or_none()

    next_slug = None
    if next_topic:
        next_progress = (
            await session.execute(
                select(UserProgress).where(UserProgress.topic_id == next_topic.id)
            )
        ).scalar_one_or_none()

        if next_progress and next_progress.theory_status == TheoryStatus.LOCKED:
            next_progress.theory_status = TheoryStatus.UNLOCKED
            next_progress.unlocked_at = datetime.now(timezone.utc)
            session.add(next_progress)
            next_slug = next_topic.slug

    await session.commit()
    return True, next_slug
