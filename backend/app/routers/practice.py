"""Practice router — extension endpoints for problem status check & session logging."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import APIRouter, Depends, HTTPException, Query

from app.database import get_session
from app.models import (
    PracticeProblem,
    PracticeSession,
    SessionStatus,
    TheoryContent,
    Topic,
    UserProgress,
    PracticeStatus,
)
from app.schemas import (
    PracticeCheckResponse,
    PracticeSessionRequest,
    PracticeSessionResponse,
)
from app.services.progress import check_and_complete_practice

router = APIRouter(prefix="/api/v1", tags=["practice"])


@router.get("/practice/check-status", response_model=PracticeCheckResponse)
async def check_practice_status(
    slug: str = Query(..., description="LeetCode/NeetCode problem slug"),
    session: AsyncSession = Depends(get_session),
):
    """Extension calls this when user opens a problem page.

    Returns unlock status and recall theory if available.
    """
    problem = (
        await session.execute(
            select(PracticeProblem).where(PracticeProblem.slug == slug)
        )
    ).scalar_one_or_none()

    if problem is None:
        raise HTTPException(
            status_code=404,
            detail=f"Problem '{slug}' is not mapped to any topic in the roadmap.",
        )

    topic = (
        await session.execute(select(Topic).where(Topic.id == problem.topic_id))
    ).scalar_one()

    progress = (
        await session.execute(
            select(UserProgress).where(UserProgress.topic_id == topic.id)
        )
    ).scalar_one_or_none()

    is_unlocked = (
        progress is not None
        and progress.practice_status in (PracticeStatus.UNLOCKED, PracticeStatus.COMPLETED)
    )

    # Check if user has solved this before
    solved_session = (
        await session.execute(
            select(PracticeSession).where(
                PracticeSession.problem_id == problem.id,
                PracticeSession.status == SessionStatus.SOLVED,
            )
        )
    ).scalar_one_or_none()

    # Load recall theory (abbreviated) if practice is unlocked
    recall_md = None
    if is_unlocked:
        theory = (
            await session.execute(
                select(TheoryContent).where(TheoryContent.topic_id == topic.id)
            )
        ).scalar_one_or_none()
        if theory:
            # Send first 1500 chars as a recall snippet
            recall_md = theory.content_markdown[:1500]
            if len(theory.content_markdown) > 1500:
                recall_md += "\n\n*... (truncated — view full theory in web app)*"

    return PracticeCheckResponse(
        problem_slug=slug,
        topic_slug=topic.slug,
        topic_name=topic.name,
        is_unlocked=is_unlocked,
        has_solved_before=solved_session is not None,
        recall_theory_markdown=recall_md,
    )


@router.post("/practice/session", response_model=PracticeSessionResponse)
async def log_practice_session(
    body: PracticeSessionRequest,
    session: AsyncSession = Depends(get_session),
):
    """Log a submission event from the browser extension.

    After logging, checks if all problems in the topic are solved
    to auto-complete practice and unlock the next topic.
    """
    problem = (
        await session.execute(
            select(PracticeProblem).where(PracticeProblem.slug == body.problem_slug)
        )
    ).scalar_one_or_none()

    if problem is None:
        raise HTTPException(
            status_code=404,
            detail=f"Problem '{body.problem_slug}' not found in roadmap.",
        )

    topic = (
        await session.execute(select(Topic).where(Topic.id == problem.topic_id))
    ).scalar_one()

    # Validate status enum
    try:
        status_enum = SessionStatus(body.status)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid status '{body.status}'. Must be ATTEMPTING, SOLVED, or FAILED.",
        )

    # Create session record
    practice_session = PracticeSession(
        problem_id=problem.id,
        status=status_enum,
        submitted_code=body.submitted_code,
        language=body.language,
        time_spent_seconds=body.time_spent_seconds,
    )
    session.add(practice_session)
    await session.commit()
    await session.refresh(practice_session)

    # Check topic completion if this was a solve
    topic_completed = False
    next_slug = None
    if status_enum == SessionStatus.SOLVED:
        topic_completed, next_slug = await check_and_complete_practice(
            session, topic.id
        )

    return PracticeSessionResponse(
        session_id=practice_session.id,
        topic_slug=topic.slug,
        topic_completed=topic_completed,
        next_topic_unlocked_slug=next_slug,
    )


@router.get("/topics/{slug}/practice-problems")
async def get_practice_problems(slug: str, session: AsyncSession = Depends(get_session)):
    """Return all practice problems for a topic and their completion status."""
    topic = (
        await session.execute(select(Topic).where(Topic.slug == slug))
    ).scalar_one_or_none()
    if topic is None:
        raise HTTPException(status_code=404, detail=f"Topic '{slug}' not found.")
        
    problems = (
        await session.execute(
            select(PracticeProblem).where(PracticeProblem.topic_id == topic.id)
        )
    ).scalars().all()
    
    result_list = []
    for p in problems:
        solved_session = (
            await session.execute(
                select(PracticeSession).where(
                    PracticeSession.problem_id == p.id,
                    PracticeSession.status == SessionStatus.SOLVED,
                )
            )
        ).scalar_one_or_none()
        
        result_list.append({
            "id": p.id,
            "slug": p.slug,
            "title": p.title,
            "difficulty": p.difficulty,
            "platform": p.platform,
            "url": p.url,
            "solved": solved_session is not None
        })
        
    return {"problems": result_list}
