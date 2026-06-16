"""Roadmap router — returns the full topic tree with progress status."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import APIRouter, Depends

from app.database import get_session
from app.models import Topic, UserProgress, TheoryStatus, PracticeStatus
from app.schemas import RoadmapResponse, TopicRoadmapItem

router = APIRouter(prefix="/api/v1", tags=["roadmap"])


@router.get("/roadmap", response_model=RoadmapResponse)
async def get_roadmap(session: AsyncSession = Depends(get_session)):
    """Return all topics ordered by sequence with their progress status."""
    result = await session.execute(
        select(Topic, UserProgress)
        .outerjoin(UserProgress, UserProgress.topic_id == Topic.id)
        .order_by(Topic.sequence_order)
    )
    rows = result.all()

    items = []
    for topic, progress in rows:
        items.append(
            TopicRoadmapItem(
                topic_slug=topic.slug,
                name=topic.name,
                sequence_order=topic.sequence_order,
                theory_status=progress.theory_status if progress else TheoryStatus.LOCKED,
                practice_status=progress.practice_status if progress else PracticeStatus.LOCKED,
            )
        )

    return RoadmapResponse(roadmap=items)
