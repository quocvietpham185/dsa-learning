"""AI Router & Caching Service.

Implements sequential fallback: Gemini -> Groq -> OpenRouter.
Utilizes SQLite-based cache to minimize API calls and handle rate limits (429).
Includes clean JSON parsing and fallback mock responses for developer sandbox.
"""

import hashlib
import json
import logging
from typing import Any, Dict, Optional, Tuple

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import AIResponseCache

from app.services.rag import search_rag

logger = logging.getLogger(__name__)


def generate_cache_key(problem_slug: str, request_type: str, code: str, extra: str = "") -> str:
    """Generate a unique SHA-256 hash for cache lookup."""
    payload = f"{problem_slug}:{request_type}:{code}:{extra}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


async def get_cached_response(session: AsyncSession, cache_key: str) -> Optional[AIResponseCache]:
    """Retrieve response from cache database."""
    result = await session.execute(
        select(AIResponseCache).where(AIResponseCache.cache_key == cache_key)
    )
    return result.scalar_one_or_none()


async def save_cached_response(
    session: AsyncSession,
    cache_key: str,
    provider: str,
    response_text: str,
    response_json: Optional[str] = None,
) -> AIResponseCache:
    """Save raw and JSON response to cache database."""
    cache_entry = AIResponseCache(
        cache_key=cache_key,
        provider_used=provider,
        response_text=response_text,
        response_json=response_json,
    )
    session.add(cache_entry)
    await session.commit()
    await session.refresh(cache_entry)
    return cache_entry


def clean_and_parse_json(text: str) -> Dict[str, Any]:
    """Strip markdown code fence blocks if present, and parse JSON."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        # Find first newline
        first_newline = cleaned.find("\n")
        if first_newline != -1:
            cleaned = cleaned[first_newline:].strip()
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3].strip()
    return json.loads(cleaned)


# ---------------------------------------------------------------------------
# Sandbox Mock Generator for Developer Local Setup
# ---------------------------------------------------------------------------

def get_mock_response(problem_slug: str, request_type: str, code: str, extra: str = "") -> Tuple[str, str]:
    """Generate high-quality mock responses for local dev when no keys are provided."""
    logger.info(f"Generating local mock response for {request_type} on {problem_slug}")
    
    if request_type == "explain":
        if problem_slug in ("two-sum", "two-sum-ii-input-array-is-sorted"):
            mock_data = {
                "explanation_markdown": (
                    "## Approach: Hash Map (Single Pass)\n\n"
                    "Since the target is to find two numbers that sum up to a specific value, "
                    "we can optimize the O(N^2) brute-force search by keeping track of the numbers "
                    "we have visited so far and their indices.\n\n"
                    "### Step-by-Step Algorithm:\n"
                    "1. Initialize an empty dictionary `seen = {}`.\n"
                    "2. Iterate through the array `nums` using both index `i` and value `num`.\n"
                    "3. Compute the complement: `complement = target - num`.\n"
                    "4. If `complement` is in `seen`, return `[seen[complement], i]`.\n"
                    "5. Otherwise, record the index of `num` in the dict: `seen[num] = i`.\n\n"
                    "### Complexity Analysis:\n"
                    "- **Time Complexity:** O(N) because we traverse the list exactly once. Each lookup in the hash map takes O(1) time.\n"
                    "- **Space Complexity:** O(N) because we store at most N elements in the hash map."
                ),
                "time_complexity": "O(N)",
                "space_complexity": "O(N)"
            }
        else:
            mock_data = {
                "explanation_markdown": (
                    f"## Sandbox Review: {problem_slug.replace('-', ' ').title()}\n\n"
                    "This is a fallback sandbox explanation. To see production AI reviews, configure `GEMINI_API_KEY` in `.env`.\n\n"
                    "### Recommended Guidelines:\n"
                    "- **Identify Bottlenecks:** Look for nested loops or duplicate traversals.\n"
                    "- **Optimize Space vs Time:** Can you trade O(N) memory (e.g. hash sets/maps) for O(N) runtime instead of O(N^2)?\n"
                    "- **Edge Cases:** Handle empty inputs, single element arrays, negative numbers, or duplicates gracefully."
                ),
                "time_complexity": "O(N)",
                "space_complexity": "O(1)"
            }
        return json.dumps(mock_data), "mock_sandbox"

    elif request_type == "visualize":
        # Simulate simple step-by-step pointers
        if problem_slug in ("two-sum", "two-sum-ii-input-array-is-sorted"):
            mock_data = {
                "data_structure_type": "array",
                "steps": [
                    {
                        "step_index": 0,
                        "description": "Initialize searching pointers. For two-sum, we check numbers to find target complement.",
                        "variables": {"i": 0, "num": 2, "target": 9, "seen": {}},
                        "structure_state": {
                          "array": [2, 7, 11, 15],
                          "pointers": {"i": [0]},
                          "highlights": []
                        }
                    },
                    {
                        "step_index": 1,
                        "description": "Complement (7 = 9 - 2) is not in seen dictionary. Store {2: 0} and step forward.",
                        "variables": {"i": 1, "num": 7, "target": 9, "seen": {"2": 0}},
                        "structure_state": {
                          "array": [2, 7, 11, 15],
                          "pointers": {"i": [1]},
                          "highlights": [0]
                        }
                    },
                    {
                        "step_index": 2,
                        "description": "Complement (2 = 9 - 7) is found in seen dictionary! Return [0, 1].",
                        "variables": {"i": 1, "num": 7, "target": 9, "seen": {"2": 0}},
                        "structure_state": {
                          "array": [2, 7, 11, 15],
                          "pointers": {"i": [1], "seen_match": [0]},
                          "highlights": [0, 1]
                        }
                    }
                ]
            }
        else:
            mock_data = {
                "data_structure_type": "array",
                "steps": [
                    {
                        "step_index": 0,
                        "description": "Initialize scanning variables.",
                        "variables": {"index": 0},
                        "structure_state": {
                            "array": [1, 2, 3, 4, 5],
                            "pointers": {"ptr": [0]},
                            "highlights": []
                        }
                    },
                    {
                        "step_index": 1,
                        "description": "Examine index 1.",
                        "variables": {"index": 1},
                        "structure_state": {
                            "array": [1, 2, 3, 4, 5],
                            "pointers": {"ptr": [1]},
                            "highlights": [1]
                        }
                    },
                    {
                        "step_index": 2,
                        "description": "Execution complete.",
                        "variables": {"index": 4},
                        "structure_state": {
                            "array": [1, 2, 3, 4, 5],
                            "pointers": {"ptr": [4]},
                            "highlights": [4]
                        }
                    }
                ]
            }
        return json.dumps(mock_data), "mock_sandbox"
        
    return "{}", "mock_sandbox"


# ---------------------------------------------------------------------------
# LLM Providers Calls
# ---------------------------------------------------------------------------

async def call_gemini(prompt: str, system_instruction: str, is_json: bool = False) -> str:
    """Call Google Gemini 1.5/2.5 Flash API."""
    if not settings.GEMINI_API_KEY:
        raise ValueError("Gemini API key is not configured.")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={settings.GEMINI_API_KEY}"
    
    headers = {"Content-Type": "application/json"}
    
    contents = [{"parts": [{"text": f"{system_instruction}\n\nUser Request:\n{prompt}"}]}]
    payload: Dict[str, Any] = {"contents": contents}
    
    if is_json:
        payload["generationConfig"] = {
            "responseMimeType": "application/json"
        }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
        
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return text
        except (KeyError, IndexError) as e:
            raise RuntimeError(f"Unexpected response format from Gemini: {data}") from e


async def call_groq(prompt: str, system_instruction: str, is_json: bool = False) -> str:
    """Call Groq API with Llama 3.1 8B."""
    if not settings.GROQ_API_KEY:
        raise ValueError("Groq API key is not configured.")

    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    
    payload = {
        "model": "llama-3.1-8b-instant",
        "messages": [
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }
    
    if is_json:
        payload["response_format"] = {"type": "json_object"}

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
        
        try:
            text = data["choices"][0]["message"]["content"]
            return text
        except (KeyError, IndexError) as e:
            raise RuntimeError(f"Unexpected response format from Groq: {data}") from e


async def call_openrouter(prompt: str, system_instruction: str, is_json: bool = False) -> str:
    """Call OpenRouter API with Llama-3-8B Instruct Free."""
    if not settings.OPENROUTER_API_KEY:
        raise ValueError("OpenRouter API key is not configured.")

    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }
    
    payload = {
        "model": "meta-llama/llama-3-8b-instruct:free",
        "messages": [
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }
    
    if is_json:
        payload["response_format"] = {"type": "json_object"}

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
        
        try:
            text = data["choices"][0]["message"]["content"]
            return text
        except (KeyError, IndexError) as e:
            raise RuntimeError(f"Unexpected response format from OpenRouter: {data}") from e


# ---------------------------------------------------------------------------
# Fallback Orchestration Router
# ---------------------------------------------------------------------------

async def call_llm_with_fallback(
    prompt: str,
    system_instruction: str,
    is_json: bool = False,
    problem_slug: str = "",
    request_type: str = "",
    session: Optional[AsyncSession] = None,
) -> Tuple[str, str]:
    """Execute LLM call checking providers in order: Gemini -> Groq -> OpenRouter.
    
    Returns (response_text, provider_name).
    If all keys are missing and we are in debug mode, fallback to local mock generation.
    """
    if session and problem_slug:
        query = problem_slug.replace("-", " ")
        try:
            rag_results = await search_rag(session, query=query, limit=3)
            if rag_results:
                rag_context = "\n\n".join([
                    f"[Reference Context from {res['filename']} (Page {res['page_number'] or 'N/A'})]\n{res['content']}"
                    for res in rag_results
                ])
                prompt = (
                    f"Use the following reference textbook context to help guide your explanation "
                    f"and ensure technical accuracy:\n{rag_context}\n\n"
                    f"User Prompt:\n{prompt}"
                )
        except Exception as e:
            logger.warning(f"Failed to fetch RAG context for prompt: {e}")

    has_any_key = any([settings.GEMINI_API_KEY, settings.GROQ_API_KEY, settings.OPENROUTER_API_KEY])
    
    if not has_any_key:
        if settings.DEBUG:
            return get_mock_response(problem_slug, request_type, prompt)
        else:
            raise RuntimeError("No AI API keys are configured, and debug sandbox mode is disabled.")

    providers = [
        ("gemini", call_gemini),
        ("groq", call_groq),
        ("openrouter", call_openrouter),
    ]

    last_error = None
    for name, func in providers:
        try:
            logger.info(f"Attempting to call AI provider: {name}")
            response_text = await func(prompt, system_instruction, is_json)
            logger.info(f"AI provider {name} succeeded.")
            return response_text, name
        except Exception as e:
            logger.warning(f"AI provider {name} failed: {e}")
            last_error = e

    # If all failed, check if we can fallback to mock under debug
    if settings.DEBUG:
        logger.warning("All configured LLM providers failed. Falling back to local mock in debug mode.")
        return get_mock_response(problem_slug, request_type, prompt)

    raise RuntimeError(
        f"All AI providers exhausted or rate-limited. Last error: {last_error}"
    )
