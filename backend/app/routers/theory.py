"""Theory router — serves theory markdown content per topic."""

import json
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import APIRouter, Depends, HTTPException

from app.database import get_session
from app.models import Topic, TheoryContent, UserProgress, TheoryStatus
from app.schemas import TheoryResponse

router = APIRouter(prefix="/api/v1", tags=["theory"])


@router.get("/topics/{slug}/theory", response_model=TheoryResponse)
async def get_theory(slug: str, session: AsyncSession = Depends(get_session)):
    """Return theory content for a topic. Returns 403 if topic is LOCKED."""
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

    theory = (
        await session.execute(
            select(TheoryContent).where(TheoryContent.topic_id == topic.id)
        )
    ).scalar_one_or_none()

    if theory is None:
        raise HTTPException(
            status_code=404,
            detail=f"Theory content for topic '{slug}' has not been created yet.",
        )

    visual = None
    if theory.visual_example_json:
        try:
            visual = json.loads(theory.visual_example_json)
        except json.JSONDecodeError:
            visual = None

    return TheoryResponse(
        topic_slug=topic.slug,
        name=topic.name,
        theory_status=progress.theory_status,
        content_markdown=theory.content_markdown,
        visual_example=visual,
    )
