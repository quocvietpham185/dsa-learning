"""End-to-end integration tests for the Algorithm Learning System backend."""

import pytest
import httpx
from sqlmodel import select, SQLModel
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

import pytest_asyncio
from app.main import app
from app.database import get_session
from app.models import (
    Topic,
    TheoryContent,
    Quiz,
    PracticeProblem,
    UserProgress,
    QuizAttempt,
    PracticeSession,
    SpacedRepetitionCard,
    AIResponseCache,
    TheoryStatus,
    PracticeStatus,
)
from app.config import settings

import os

# Test database URL (file-based to ensure connection pool shares the database)
TEST_DB_FILE = "./test_temp.db"
TEST_DB_URL = f"sqlite+aiosqlite:///{TEST_DB_FILE}"

# Setup sqlite engine for testing
engine = create_async_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
)
async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)



@pytest_asyncio.fixture(autouse=True)
async def prepare_database():
    """Initialise clean database schema for each test."""
    # Ensure any old test DB file is removed
    await engine.dispose()
    for ext in ("", "-wal", "-shm"):
        file_path = f"{TEST_DB_FILE}{ext}"
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass

    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
        from sqlalchemy import text
        await conn.execute(text("""
            CREATE VIRTUAL TABLE IF NOT EXISTS rag_chunks_fts USING fts5(
                chunk_id UNINDEXED,
                content
            );
        """))
    
    # Seed minimal data for testing the flow
    async with async_session() as session:
        # 1. Add some topics
        t1 = Topic(slug="big-o", name="Big-O Notation", sequence_order=1)
        t2 = Topic(slug="array-string", name="Array & String", sequence_order=2)
        session.add_all([t1, t2])
        await session.commit()
        
        # 2. Add theory contents
        from app.models import TheoryContent
        tc1 = TheoryContent(topic_id=t1.id, content_markdown="# Big-O Theory", visual_example_json='{"type": "mock"}')
        tc2 = TheoryContent(topic_id=t2.id, content_markdown="# Array Theory")
        session.add_all([tc1, tc2])
        
        # 3. Add quiz
        from app.models import Quiz
        q1 = Quiz(
            topic_id=t1.id,
            question_text="Is O(1) constant?",
            options_json='["Yes", "No"]',
            correct_option_index=0,
            explanation="O(1) means constant runtime."
        )
        session.add(q1)
        
        # 4. Add practice problem
        from app.models import PracticeProblem, Difficulty, Platform
        p1 = PracticeProblem(
            topic_id=t1.id,
            slug="contains-duplicate",
            title="Contains Duplicate",
            difficulty=Difficulty.EASY,
            platform=Platform.LEETCODE,
            url="http://example.com"
        )
        session.add(p1)
        await session.commit()
        
        # 5. Add progress rows
        from app.services.progress import ensure_progress_rows
        await ensure_progress_rows(session)
        
    yield
    
    # Clean up and release database locks
    await engine.dispose()
    for ext in ("", "-wal", "-shm"):
        file_path = f"{TEST_DB_FILE}{ext}"
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass



async def get_test_db_session():
    """Dependency override yielding async session connected to the test database."""
    async with async_session() as session:
        yield session


# Override DB dependency in app
app.dependency_overrides[get_session] = get_test_db_session



@pytest.mark.asyncio
async def test_roadmap_flow_unlocked_transitions():
    """Test full user journey: Quiz completion, unlocking practice, completing problems, and next topic unlocking."""
    
    async with httpx.AsyncClient(app=app, base_url="http://test") as client:
        # --- 1. Get Roadmap ---
        resp = await client.get("/api/v1/roadmap")
        assert resp.status_code == 200
        data = resp.json()["roadmap"]
        assert len(data) == 2
        
        # Topic 1 (Big-O) is unlocked
        assert data[0]["topic_slug"] == "big-o"
        assert data[0]["theory_status"] == "UNLOCKED"
        assert data[0]["practice_status"] == "LOCKED"
        
        # Topic 2 is locked
        assert data[1]["topic_slug"] == "array-string"
        assert data[1]["theory_status"] == "LOCKED"
        assert data[1]["practice_status"] == "LOCKED"

        # --- 2. Attempt locked Topic 2 ---
        resp = await client.get("/api/v1/topics/array-string/theory")
        assert resp.status_code == 403
        
        # --- 3. Read Topic 1 Theory ---
        resp = await client.get("/api/v1/topics/big-o/theory")
        assert resp.status_code == 200
        assert resp.json()["content_markdown"] == "# Big-O Theory"

        # --- 4. Get Topic 1 Quiz ---
        resp = await client.get("/api/v1/topics/big-o/quiz")
        assert resp.status_code == 200
        questions = resp.json()["questions"]
        assert len(questions) == 1
        q_id = questions[0]["question_id"]

        # --- 5. Submit Wrong Quiz Answer ---
        resp = await client.post(
            "/api/v1/topics/big-o/quiz/submit",
            json={"answers": [{"question_id": q_id, "selected_index": 1}]}
        )
        assert resp.status_code == 200
        assert resp.json()["passed"] is False
        assert resp.json()["unlocked_practice"] is False

        # --- 6. Submit Correct Quiz Answer ---
        resp = await client.post(
            "/api/v1/topics/big-o/quiz/submit",
            json={"answers": [{"question_id": q_id, "selected_index": 0}]}
        )
        assert resp.status_code == 200
        res = resp.json()
        assert res["passed"] is True
        assert res["unlocked_practice"] is True

        # Check roadmap status changed
        resp = await client.get("/api/v1/roadmap")
        roadmap = resp.json()["roadmap"]
        assert roadmap[0]["theory_status"] == "COMPLETED"
        assert roadmap[0]["practice_status"] == "UNLOCKED"

        # --- 7. Extension: Check Problem Status ---
        resp = await client.get("/api/v1/practice/check-status?slug=contains-duplicate")
        assert resp.status_code == 200
        status_data = resp.json()
        assert status_data["is_unlocked"] is True
        assert status_data["has_solved_before"] is False
        assert status_data["recall_theory_markdown"] is not None

        # --- 8. Solve Practice Problem ---
        resp = await client.post(
            "/api/v1/practice/session",
            json={
                "problem_slug": "contains-duplicate",
                "status": "SOLVED",
                "submitted_code": "def containsDuplicate(nums): return len(nums) != len(set(nums))",
                "language": "python",
                "time_spent_seconds": 120
            }
        )
        assert resp.status_code == 200
        sess_data = resp.json()
        assert sess_data["topic_completed"] is True
        assert sess_data["next_topic_unlocked_slug"] == "array-string"

        # Check roadmap: Topic 1 practice COMPLETED, Topic 2 theory UNLOCKED
        resp = await client.get("/api/v1/roadmap")
        roadmap = resp.json()["roadmap"]
        assert roadmap[0]["theory_status"] == "COMPLETED"
        assert roadmap[0]["practice_status"] == "COMPLETED"
        assert roadmap[1]["theory_status"] == "UNLOCKED"
        assert roadmap[1]["practice_status"] == "LOCKED"


@pytest.mark.asyncio
async def test_ai_router_endpoints_and_cache():
    """Test AI explain & visualize routes, validation checks, mock fallbacks, and DB caches."""
    async with httpx.AsyncClient(app=app, base_url="http://test") as client:
        # --- 1. AI Explain for a Locked topic returns 403 ---
        resp = await client.post(
            "/api/v1/ai/explain",
            json={
                "problem_slug": "contains-duplicate",
                "submitted_code": "print('hello')",
                "status": "FAILED"
            }
        )
        # Because we haven't unlocked practice for "big-o" topic in this test context
        assert resp.status_code == 403

        # Let's unlock "big-o" practice first in database directly
        async with async_session() as session:
            progress = (await session.execute(
                select(UserProgress).join(Topic).where(Topic.slug == "big-o")
            )).scalar_one()
            progress.theory_status = TheoryStatus.COMPLETED
            progress.practice_status = PracticeStatus.UNLOCKED
            session.add(progress)
            await session.commit()

        # --- 2. AI Explain query on unlocked topic ---
        resp = await client.post(
            "/api/v1/ai/explain",
            json={
                "problem_slug": "contains-duplicate",
                "submitted_code": "def containsDuplicate(nums): return False",
                "status": "FAILED"
            }
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "explanation_markdown" in data
        assert data["time_complexity"] != "N/A"
        assert data["cache_hit"] is False  # First call should be cache miss

        # Verify entry exists in database cache
        async with async_session() as session:
            caches = (await session.execute(select(AIResponseCache))).scalars().all()
            assert len(caches) == 1
            assert caches[0].provider_used == "mock_sandbox"

        # --- 3. Duplicate AI Explain query returns cache hit ---
        resp = await client.post(
            "/api/v1/ai/explain",
            json={
                "problem_slug": "contains-duplicate",
                "submitted_code": "def containsDuplicate(nums): return False",
                "status": "FAILED"
            }
        )
        assert resp.status_code == 200
        assert resp.json()["cache_hit"] is True

        # --- 4. AI Visualize query ---
        resp = await client.post(
            "/api/v1/ai/visualize",
            json={
                "problem_slug": "contains-duplicate",
                "submitted_code": "def containsDuplicate(nums): return False",
                "test_case_input": "[1, 2, 3, 1]"
            }
        )
        assert resp.status_code == 200
        vis_data = resp.json()
        assert vis_data["data_structure_type"] == "array"
        assert len(vis_data["steps"]) > 0
        assert "description" in vis_data["steps"][0]


@pytest.mark.asyncio
async def test_rag_ingest_and_search():
    """Test RAG ingestion endpoint, direct search, and AI router RAG context integration."""
    async with httpx.AsyncClient(app=app, base_url="http://test") as client:
        # 1. Ingest a sample markdown text document
        files = {
            "file": (
                "big_o_cheatsheet.md", 
                b"# Big-O Cheat Sheet\nThis reference contains details about constant time O(1) and linear time O(N).\nContains duplicate check runs in O(N) time with a hash set.", 
                "text/markdown"
            )
        }
        resp = await client.post("/api/v1/admin/ingest", files=files)
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        assert data["filename"] == "big_o_cheatsheet.md"
        
        # 2. Check that RAG tables have the data
        async with async_session() as session:
            from app.models import RAGDocument, RAGChunk
            from app.services.rag import search_rag
            
            docs = (await session.execute(select(RAGDocument))).scalars().all()
            assert len(docs) == 1
            assert docs[0].filename == "big_o_cheatsheet.md"
            
            chunks = (await session.execute(select(RAGChunk))).scalars().all()
            assert len(chunks) > 0
            
            # Test direct search
            results = await search_rag(session, query="duplicate", limit=3)
            assert len(results) > 0
            assert any("Contains duplicate" in res["content"] for res in results)
            
        # 3. Unlock big-o practice first to call AI explain
        async with async_session() as session:
            progress = (await session.execute(
                select(UserProgress).join(Topic).where(Topic.slug == "big-o")
            )).scalar_one()
            progress.theory_status = TheoryStatus.COMPLETED
            progress.practice_status = PracticeStatus.UNLOCKED
            session.add(progress)
            await session.commit()
            
        # 4. Trigger explain endpoint, which should fetch RAG context
        # (We use "contains-duplicate" as the slug, which matches the chunk we uploaded!)
        resp = await client.post(
            "/api/v1/ai/explain",
            json={
                "problem_slug": "contains-duplicate",
                "submitted_code": "def containsDuplicate(nums): return False",
                "status": "FAILED"
            }
        )
        assert resp.status_code == 200
        assert "explanation_markdown" in resp.json()

