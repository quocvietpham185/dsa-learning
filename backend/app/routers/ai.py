"""AI router — endpoints for code explanations and execution step visualizations."""

import json
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import APIRouter, Depends, HTTPException

from app.database import get_session
from app.models import PracticeProblem, Topic, UserProgress, PracticeStatus
from app.schemas import (
    ExplainRequest,
    ExplainResponse,
    VisualizeRequest,
    VisualizeResponse,
    ErrorResponse,
)
from app.services.ai import (
    generate_cache_key,
    get_cached_response,
    save_cached_response,
    call_llm_with_fallback,
    clean_and_parse_json,
)

router = APIRouter(prefix="/api/v1", tags=["ai"])


@router.post(
    "/ai/explain",
    response_model=ExplainResponse,
    responses={429: {"model": ErrorResponse}, 403: {"description": "Topic is locked"}},
)
async def explain_code(
    body: ExplainRequest,
    session: AsyncSession = Depends(get_session),
):
    """Analyze user submitted code and generate explanation. Checks cache first."""
    # 1. Look up the practice problem in roadmap
    problem = (
        await session.execute(
            select(PracticeProblem).where(PracticeProblem.slug == body.problem_slug)
        )
    ).scalar_one_or_none()

    if problem is None:
        raise HTTPException(
            status_code=404,
            detail=f"Problem '{body.problem_slug}' is not mapped to any roadmap topic.",
        )

    # 2. Check if the topic's practice is unlocked
    topic = (
        await session.execute(select(Topic).where(Topic.id == problem.topic_id))
    ).scalar_one()

    progress = (
        await session.execute(
            select(UserProgress).where(UserProgress.topic_id == topic.id)
        )
    ).scalar_one_or_none()

    if progress is None or progress.practice_status == PracticeStatus.LOCKED:
        raise HTTPException(
            status_code=403,
            detail=f"Practice for topic '{topic.name}' is currently locked. Complete the quiz first.",
        )

    # 3. Check cache
    cache_key = generate_cache_key(
        problem_slug=body.problem_slug,
        request_type="explain",
        code=body.submitted_code,
        extra=body.status,
    )
    cached = await get_cached_response(session, cache_key)
    if cached:
        try:
            parsed = json.loads(cached.response_text)
            return ExplainResponse(
                explanation_markdown=parsed.get("explanation_markdown", ""),
                time_complexity=parsed.get("time_complexity", "N/A"),
                space_complexity=parsed.get("space_complexity", "N/A"),
                cache_hit=True,
            )
        except json.JSONDecodeError:
            # If cached text is bad, proceed to call LLM
            pass

    # 4. Generate LLM prompt
    system_instruction = (
        "You are an expert full-stack developer and computer science educator.\n"
        "Your task is to analyze the user's submitted Python code for a specific algorithm problem "
        "and output a structured evaluation in JSON format.\n"
        "You MUST respond ONLY with a valid JSON object matching this schema:\n"
        "{\n"
        '  "explanation_markdown": "Markdown string explaining: 1) what went wrong or how to improve, '
        '2) the correct algorithm logic, and 3) any optimization tips.",\n'
        '  "time_complexity": "O(N) or similar complexity notation",\n'
        '  "space_complexity": "O(1) or similar complexity notation"\n'
        "}\n"
        "Do not include any wrapping markdown blocks like ```json in your raw completion. Just valid JSON."
    )

    prompt = (
        f"Problem Title: {problem.title}\n"
        f"Problem LeetCode Slug: {problem.slug}\n"
        f"Problem Difficulty: {problem.difficulty.value}\n"
        f"User Submission Status: {body.status}\n"
        f"User Submitted Code:\n{body.submitted_code}\n"
    )

    # 5. Call LLM with sequential fallback
    try:
        response_text, provider = await call_llm_with_fallback(
            prompt=prompt,
            system_instruction=system_instruction,
            is_json=True,
            problem_slug=body.problem_slug,
            request_type="explain",
            session=session,
        )
    except Exception as e:
        raise HTTPException(
            status_code=429,
            detail={
                "error": "AI_LIMIT_EXHAUSTED",
                "message": f"All free AI providers are currently rate-limited: {e}. Please retry in 60 seconds.",
                "retry_after_seconds": 60,
            },
        )

    # 6. Parse and Cache the successful response
    try:
        parsed_json = clean_and_parse_json(response_text)
        
        # Save to Cache db
        await save_cached_response(
            session=session,
            cache_key=cache_key,
            provider=provider,
            response_text=json.dumps(parsed_json),
        )

        return ExplainResponse(
            explanation_markdown=parsed_json.get("explanation_markdown", ""),
            time_complexity=parsed_json.get("time_complexity", "N/A"),
            space_complexity=parsed_json.get("space_complexity", "N/A"),
            cache_hit=False,
        )
    except Exception as e:
        # Fallback in case LLM outputs invalid JSON format
        fallback_json = {
            "explanation_markdown": (
                f"### Analysis of {problem.title}\n\n"
                f"The model completed the analysis but returned non-JSON format. Raw output:\n\n{response_text}"
            ),
            "time_complexity": "N/A",
            "space_complexity": "N/A",
        }
        await save_cached_response(
            session=session,
            cache_key=cache_key,
            provider=provider,
            response_text=json.dumps(fallback_json),
        )
        return ExplainResponse(
            explanation_markdown=fallback_json["explanation_markdown"],
            time_complexity="N/A",
            space_complexity="N/A",
            cache_hit=False,
        )


@router.post(
    "/ai/visualize",
    response_model=VisualizeResponse,
    responses={429: {"model": ErrorResponse}, 403: {"description": "Topic is locked"}},
)
async def visualize_execution(
    body: VisualizeRequest,
    session: AsyncSession = Depends(get_session),
):
    """Generate algorithm execution step sequence for custom code & test case. Checks cache."""
    # 1. Look up the practice problem in roadmap
    problem = (
        await session.execute(
            select(PracticeProblem).where(PracticeProblem.slug == body.problem_slug)
        )
    ).scalar_one_or_none()

    if problem is None:
        raise HTTPException(
            status_code=404,
            detail=f"Problem '{body.problem_slug}' not found.",
        )

    # 2. Check practice status
    topic = (
        await session.execute(select(Topic).where(Topic.id == problem.topic_id))
    ).scalar_one()

    progress = (
        await session.execute(
            select(UserProgress).where(UserProgress.topic_id == topic.id)
        )
    ).scalar_one_or_none()

    if progress is None or progress.practice_status == PracticeStatus.LOCKED:
        raise HTTPException(
            status_code=403,
            detail=f"Practice for topic '{topic.name}' is currently locked.",
        )

    # 3. Check Cache
    cache_key = generate_cache_key(
        problem_slug=body.problem_slug,
        request_type="visualize",
        code=body.submitted_code,
        extra=body.test_case_input,
    )
    cached = await get_cached_response(session, cache_key)
    if cached:
        try:
            parsed = json.loads(cached.response_text)
            return VisualizeResponse(
                data_structure_type=parsed.get("data_structure_type", "array"),
                steps=parsed.get("steps", []),
            )
        except json.JSONDecodeError:
            pass

    # 4. Generate LLM prompt
    system_instruction = (
        "You are an algorithm execution visualization engine.\n"
        "Your task is to trace the step-by-step execution of user code on a given test case.\n"
        "You MUST respond ONLY with a valid JSON object matching the following structure:\n"
        "{\n"
        '  "data_structure_type": "array" | "binary_tree" | "linked_list" | "hash_map" | "stack" | "queue",\n'
        '  "steps": [\n'
        "    {\n"
        '      "step_index": 0,\n'
        '      "description": "Short explanation of pointer updates or state checks",\n'
        '      "variables": {\n'
        '         "var_name": val\n'
        "      },\n"
        '      "structure_state": {\n'
        '         "array": [list of numbers or strings representing current container array],\n'
        '         "pointers": {\n'
        '            "pointer_label": [integer index indices, e.g. [0]]\n'
        "         },\n"
        '         "highlights": [integer indices of highlighted nodes, e.g. [1, 2]]\n'
        "      }\n"
        "    }\n"
        "  ]\n"
        "}\n"
        "Do not write any standard explanation or code fence blocks in your raw response. Output ONLY valid JSON."
    )

    prompt = (
        f"Problem Slug: {problem.slug}\n"
        f"Test Case Input: {body.test_case_input}\n"
        f"User Submitted Code:\n{body.submitted_code}\n"
    )

    # 5. Call LLM with fallback
    try:
        response_text, provider = await call_llm_with_fallback(
            prompt=prompt,
            system_instruction=system_instruction,
            is_json=True,
            problem_slug=body.problem_slug,
            request_type="visualize",
            session=session,
        )
    except Exception as e:
        raise HTTPException(
            status_code=429,
            detail={
                "error": "AI_LIMIT_EXHAUSTED",
                "message": f"All free AI providers are rate-limited: {e}. Retry in 60 seconds.",
                "retry_after_seconds": 60,
            },
        )

    # 6. Parse and Cache response
    try:
        parsed_json = clean_and_parse_json(response_text)
        
        await save_cached_response(
            session=session,
            cache_key=cache_key,
            provider=provider,
            response_text=json.dumps(parsed_json),
        )
        
        return VisualizeResponse(
            data_structure_type=parsed_json.get("data_structure_type", "array"),
            steps=parsed_json.get("steps", []),
        )
    except Exception as e:
        # Save a basic fallback step if parsing fails
        fallback_json = {
            "data_structure_type": "array",
            "steps": [
                {
                    "step_index": 0,
                    "description": f"Failed to parse AI execution trace. Raw content: {response_text[:300]}...",
                    "variables": {},
                    "structure_state": {
                        "array": [],
                        "pointers": {},
                        "highlights": [],
                    },
                }
            ],
        }
        await save_cached_response(
            session=session,
            cache_key=cache_key,
            provider=provider,
            response_text=json.dumps(fallback_json),
        )
        return VisualizeResponse(
            data_structure_type="array",
            steps=fallback_json["steps"],
        )
