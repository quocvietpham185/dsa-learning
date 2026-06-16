"""Seed script — populates DB with 20 roadmap topics, sample theory, quizzes, and practice problems.

Run: python -m app.seed
"""

import asyncio
import json

from sqlmodel import select

from app.database import engine, async_session, init_db
from app.models import (
    Topic,
    TheoryContent,
    Quiz,
    PracticeProblem,
    Difficulty,
    Platform,
)
from app.services.progress import ensure_progress_rows


# ---------------------------------------------------------------------------
# Roadmap topics (20 topics, ordered)
# ---------------------------------------------------------------------------

TOPICS = [
    {"slug": "big-o", "name": "Big-O Notation", "seq": 1,
     "desc": "Time & space complexity analysis fundamentals."},
    {"slug": "array-string", "name": "Array & String", "seq": 2,
     "desc": "Core array manipulation, string processing patterns."},
    {"slug": "hashing", "name": "Hashing", "seq": 3,
     "desc": "Hash maps, hash sets, frequency counting."},
    {"slug": "two-pointers", "name": "Two Pointers", "seq": 4,
     "desc": "Opposite-direction and same-direction pointer techniques."},
    {"slug": "sliding-window", "name": "Sliding Window", "seq": 5,
     "desc": "Fixed and variable-size window patterns."},
    {"slug": "stack-queue", "name": "Stack & Queue", "seq": 6,
     "desc": "LIFO/FIFO structures, monotonic stacks."},
    {"slug": "linked-list", "name": "Linked List", "seq": 7,
     "desc": "Singly/doubly linked lists, fast & slow pointers."},
    {"slug": "tree-bst", "name": "Tree & BST", "seq": 8,
     "desc": "Binary trees, BST properties, tree traversals."},
    {"slug": "heap", "name": "Heap / Priority Queue", "seq": 9,
     "desc": "Min-heap, max-heap, top-K problems."},
    {"slug": "trie", "name": "Trie", "seq": 10,
     "desc": "Prefix tree for string search and autocomplete."},
    {"slug": "graph-basic", "name": "Graph Basics", "seq": 11,
     "desc": "Adjacency list/matrix, graph representations."},
    {"slug": "binary-search", "name": "Binary Search", "seq": 12,
     "desc": "Search space reduction, boundary finding."},
    {"slug": "recursion-backtracking", "name": "Recursion & Backtracking", "seq": 13,
     "desc": "Recursive thinking, constraint satisfaction, pruning."},
    {"slug": "dfs-bfs", "name": "DFS & BFS", "seq": 14,
     "desc": "Depth-first and breadth-first traversal/search."},
    {"slug": "greedy", "name": "Greedy Algorithms", "seq": 15,
     "desc": "Locally optimal choices, activity selection, intervals."},
    {"slug": "dynamic-programming", "name": "Dynamic Programming", "seq": 16,
     "desc": "1D, 2D DP, knapsack variants, state transitions."},
    {"slug": "union-find", "name": "Union-Find", "seq": 17,
     "desc": "Disjoint set union with path compression and union by rank."},
    {"slug": "graph-advanced", "name": "Graph Advanced", "seq": 18,
     "desc": "Dijkstra, topological sort, shortest paths."},
    {"slug": "intervals", "name": "Intervals", "seq": 19,
     "desc": "Merge, insert, overlapping interval problems."},
    {"slug": "bit-manipulation", "name": "Bit Manipulation", "seq": 20,
     "desc": "Bitwise operations, XOR tricks, bit masks."},
]


# ---------------------------------------------------------------------------
# Sample theory content (first 4 topics — others can be added via RAG later)
# ---------------------------------------------------------------------------

THEORY = {
    "big-o": {
        "markdown": """# Big-O Notation

## What is Big-O?
Big-O notation describes the **upper bound** of an algorithm's growth rate as the input size increases. It answers: *"How does the runtime/space scale?"*

## Common Complexities (fastest → slowest)

| Notation | Name | Example |
|----------|------|---------|
| O(1) | Constant | Array index access |
| O(log N) | Logarithmic | Binary search |
| O(N) | Linear | Single loop over array |
| O(N log N) | Linearithmic | Merge sort |
| O(N²) | Quadratic | Nested loops |
| O(2^N) | Exponential | Recursive Fibonacci |

## Rules of Thumb
1. **Drop constants**: O(2N) → O(N)
2. **Drop lower-order terms**: O(N² + N) → O(N²)
3. **Different inputs → different variables**: O(A + B), not O(N)

## Space Complexity
Same notation but measures **memory usage** instead of time.
- In-place algorithms: O(1) extra space
- Creating a copy of input: O(N) space
""",
        "visual": {
            "type": "chart",
            "title": "Growth Rate Comparison",
            "x_label": "Input Size (N)",
            "y_label": "Operations",
            "series": [
                {"name": "O(1)", "data": [1, 1, 1, 1, 1]},
                {"name": "O(log N)", "data": [0, 1, 2, 3, 3.3]},
                {"name": "O(N)", "data": [1, 10, 100, 1000, 10000]},
                {"name": "O(N²)", "data": [1, 100, 10000, 1000000, 100000000]},
            ],
        },
    },
    "array-string": {
        "markdown": """# Array & String

## Arrays
An array stores elements in **contiguous memory**. Access by index is O(1), but insertion/deletion at arbitrary positions is O(N).

## Key Patterns
1. **Two-pass**: First pass to gather info, second pass to build result.
2. **In-place modification**: Swap elements to avoid extra space.
3. **Prefix sum**: Precompute cumulative sums for O(1) range queries.

## String Specifics
- Strings in Python are **immutable** — concatenation in a loop is O(N²).
- Use `list` + `''.join()` for O(N) string building.
- Common: palindrome check, anagram detection, substring search.

## Complexity Cheat Sheet
| Operation | Array | String |
|-----------|-------|--------|
| Access | O(1) | O(1) |
| Search | O(N) | O(N) |
| Insert (end) | O(1) amortized | O(N) new string |
| Insert (mid) | O(N) | O(N) |
""",
        "visual": {
            "type": "array",
            "title": "Array Index Access",
            "initial_state": [10, 20, 30, 40, 50],
            "highlights": [{"index": 2, "label": "arr[2] = 30, O(1)"}],
        },
    },
    "hashing": {
        "markdown": """# Hashing

## Hash Map (Dictionary)
A hash map maps **keys → values** with average O(1) lookup, insert, and delete.

## When to Use
- Frequency counting: count occurrences of elements
- Two Sum pattern: store complement → instant lookup
- Grouping: group anagrams by sorted key
- Deduplication: detect duplicates in O(N)

## Python Built-ins
```python
from collections import Counter, defaultdict

# Counter — frequency in one line
freq = Counter([1, 2, 2, 3, 3, 3])  # {3: 3, 2: 2, 1: 1}

# defaultdict — auto-initialize missing keys
graph = defaultdict(list)
graph[1].append(2)
```

## Hash Set
Same as hash map but stores only keys. Use for membership tests.

## Collision Handling
- Chaining: each bucket is a linked list
- Open addressing: probe for next empty slot
""",
        "visual": {
            "type": "hash_map",
            "title": "Hash Map Lookup",
            "entries": [
                {"key": "apple", "hash": 3, "value": 5},
                {"key": "banana", "hash": 1, "value": 2},
                {"key": "cherry", "hash": 3, "value": 8},
            ],
            "buckets": 5,
        },
    },
    "two-pointers": {
        "markdown": """# Two Pointers

## Core Idea
Use two pointers (indices) that move toward each other or in the same direction to solve problems in O(N) time.

## Patterns

### 1. Opposite Direction (Sorted Array)
```python
def two_sum_sorted(nums, target):
    left, right = 0, len(nums) - 1
    while left < right:
        s = nums[left] + nums[right]
        if s == target:
            return [left, right]
        elif s < target:
            left += 1
        else:
            right -= 1
```

### 2. Same Direction (Fast & Slow)
```python
def remove_duplicates(nums):
    slow = 0
    for fast in range(1, len(nums)):
        if nums[fast] != nums[slow]:
            slow += 1
            nums[slow] = nums[fast]
    return slow + 1
```

## When to Use
- Array is **sorted** (or can be sorted)
- Need to find **pairs** with a certain property
- Remove duplicates / partition in-place
""",
        "visual": {
            "type": "array",
            "title": "Two Pointers: Two Sum II",
            "initial_state": [2, 7, 11, 15],
            "target": 9,
            "pointers": {"L": 0, "R": 3},
        },
    },
}


# ---------------------------------------------------------------------------
# Sample quizzes (3-5 questions per topic, first 4 topics)
# ---------------------------------------------------------------------------

QUIZZES = {
    "big-o": [
        {
            "q": "What is the time complexity of accessing an element in an array by index?",
            "opts": ["O(N)", "O(1)", "O(log N)", "O(N²)"],
            "ans": 1,
            "exp": "Array index access is O(1) because arrays use contiguous memory with constant-offset calculation.",
        },
        {
            "q": "O(3N² + 5N + 100) simplifies to?",
            "opts": ["O(3N²)", "O(N² + N)", "O(N²)", "O(100)"],
            "ans": 2,
            "exp": "Drop constants and lower-order terms: 3N² → N², 5N and 100 are dominated.",
        },
        {
            "q": "What is the time complexity of binary search on a sorted array of N elements?",
            "opts": ["O(N)", "O(N²)", "O(log N)", "O(1)"],
            "ans": 2,
            "exp": "Binary search halves the search space each step → log₂(N) steps.",
        },
        {
            "q": "If function A is O(N) and function B is O(M), what is the complexity of calling A then B?",
            "opts": ["O(N × M)", "O(N + M)", "O(max(N, M))", "O(N)"],
            "ans": 1,
            "exp": "Sequential operations add: O(N) + O(M) = O(N + M). Use different variables for different inputs.",
        },
    ],
    "array-string": [
        {
            "q": "Why is string concatenation in a loop O(N²) in Python?",
            "opts": [
                "Python strings are mutable",
                "Each concatenation creates a new string object",
                "Python uses linked lists for strings",
                "Strings are stored in hash maps",
            ],
            "ans": 1,
            "exp": "Strings are immutable — each += creates a new copy, leading to 1+2+3+...+N = O(N²) total work.",
        },
        {
            "q": "What is the time complexity of inserting at the beginning of a Python list?",
            "opts": ["O(1)", "O(log N)", "O(N)", "O(N²)"],
            "ans": 2,
            "exp": "All existing elements must shift right by one position → O(N).",
        },
        {
            "q": "Which technique gives O(1) range sum queries after O(N) preprocessing?",
            "opts": ["Binary search", "Two pointers", "Prefix sum", "Hash map"],
            "ans": 2,
            "exp": "Prefix sum: prefix[j] - prefix[i] gives sum of range [i, j) in O(1).",
        },
    ],
    "hashing": [
        {
            "q": "What is the average time complexity of a hash map lookup?",
            "opts": ["O(N)", "O(log N)", "O(1)", "O(N²)"],
            "ans": 2,
            "exp": "Hash maps compute the bucket index in O(1) on average (assuming good hash function).",
        },
        {
            "q": "In the Two Sum problem, what do we store in the hash map?",
            "opts": [
                "The sorted array",
                "Each number's complement (target - num) mapped to its index",
                "All pairs of numbers",
                "The frequency of each number",
            ],
            "ans": 1,
            "exp": "Store {num: index}. For each new num, check if (target - num) exists in the map.",
        },
        {
            "q": "What Python class automatically initializes missing dictionary keys?",
            "opts": ["Counter", "defaultdict", "OrderedDict", "set"],
            "ans": 1,
            "exp": "defaultdict(list) auto-creates an empty list for any new key accessed.",
        },
    ],
    "two-pointers": [
        {
            "q": "When is the two-pointer technique most applicable?",
            "opts": [
                "When the array is unsorted and we need all subsets",
                "When the array is sorted or we can sort it first",
                "When we need to use recursion",
                "When we need O(N²) comparisons",
            ],
            "ans": 1,
            "exp": "Two pointers work best on sorted arrays where pointer movement direction depends on comparison with target.",
        },
        {
            "q": "In the opposite-direction two-pointer pattern, if current sum > target, which pointer moves?",
            "opts": ["Left pointer moves right", "Right pointer moves left", "Both pointers move", "Neither moves"],
            "ans": 1,
            "exp": "If sum is too large, move right pointer left to decrease the sum.",
        },
        {
            "q": "What is the time complexity of the two-pointer approach for Two Sum II (sorted array)?",
            "opts": ["O(N log N)", "O(N²)", "O(N)", "O(1)"],
            "ans": 2,
            "exp": "Each pointer moves at most N times total → O(N).",
        },
    ],
}


# ---------------------------------------------------------------------------
# Sample practice problems (NeetCode 150 subset, first 4 topics)
# ---------------------------------------------------------------------------

PROBLEMS = {
    "big-o": [],  # Big-O is theory-only, no coding problems
    "array-string": [
        {"slug": "contains-duplicate", "title": "Contains Duplicate", "diff": "EASY",
         "url": "https://leetcode.com/problems/contains-duplicate/"},
        {"slug": "valid-anagram", "title": "Valid Anagram", "diff": "EASY",
         "url": "https://leetcode.com/problems/valid-anagram/"},
        {"slug": "two-sum", "title": "Two Sum", "diff": "EASY",
         "url": "https://leetcode.com/problems/two-sum/"},
    ],
    "hashing": [
        {"slug": "group-anagrams", "title": "Group Anagrams", "diff": "MEDIUM",
         "url": "https://leetcode.com/problems/group-anagrams/"},
        {"slug": "top-k-frequent-elements", "title": "Top K Frequent Elements", "diff": "MEDIUM",
         "url": "https://leetcode.com/problems/top-k-frequent-elements/"},
    ],
    "two-pointers": [
        {"slug": "valid-palindrome", "title": "Valid Palindrome", "diff": "EASY",
         "url": "https://leetcode.com/problems/valid-palindrome/"},
        {"slug": "two-sum-ii-input-array-is-sorted", "title": "Two Sum II", "diff": "MEDIUM",
         "url": "https://leetcode.com/problems/two-sum-ii-input-array-is-sorted/"},
        {"slug": "3sum", "title": "3Sum", "diff": "MEDIUM",
         "url": "https://leetcode.com/problems/3sum/"},
        {"slug": "container-with-most-water", "title": "Container With Most Water", "diff": "MEDIUM",
         "url": "https://leetcode.com/problems/container-with-most-water/"},
    ],
}


# ---------------------------------------------------------------------------
# Seed runner
# ---------------------------------------------------------------------------

async def seed():
    await init_db()

    async with async_session() as session:
        # Check if already seeded
        existing = (await session.execute(select(Topic).limit(1))).scalar_one_or_none()
        if existing:
            print("[WARN] Database already seeded. Skipping.")
            return

        print("[INFO] Seeding database...")

        # 1. Insert topics
        topic_map = {}  # slug → Topic object
        for t in TOPICS:
            topic = Topic(
                slug=t["slug"],
                name=t["name"],
                description=t["desc"],
                sequence_order=t["seq"],
            )
            session.add(topic)
            await session.flush()  # get topic.id
            topic_map[t["slug"]] = topic

        print(f"   [OK] {len(TOPICS)} topics created")

        # 2. Insert theory content
        theory_count = 0
        for slug, data in THEORY.items():
            topic = topic_map[slug]
            theory = TheoryContent(
                topic_id=topic.id,
                content_markdown=data["markdown"],
                visual_example_json=json.dumps(data["visual"]) if data.get("visual") else None,
            )
            session.add(theory)
            theory_count += 1
        print(f"   [OK] {theory_count} theory contents created")

        # 3. Insert quizzes
        quiz_count = 0
        for slug, questions in QUIZZES.items():
            topic = topic_map[slug]
            for q_data in questions:
                quiz = Quiz(
                    topic_id=topic.id,
                    question_text=q_data["q"],
                    options_json=json.dumps(q_data["opts"]),
                    correct_option_index=q_data["ans"],
                    explanation=q_data["exp"],
                )
                session.add(quiz)
                quiz_count += 1
        print(f"   [OK] {quiz_count} quiz questions created")

        # 4. Insert practice problems
        problem_count = 0
        for slug, problems in PROBLEMS.items():
            topic = topic_map[slug]
            for p_data in problems:
                problem = PracticeProblem(
                    topic_id=topic.id,
                    slug=p_data["slug"],
                    title=p_data["title"],
                    difficulty=Difficulty(p_data["diff"]),
                    platform=Platform.LEETCODE,
                    url=p_data["url"],
                )
                session.add(problem)
                problem_count += 1
        print(f"   [OK] {problem_count} practice problems mapped")

        await session.commit()

        # 5. Initialize progress rows (Topic 1 auto-unlocked)
        await ensure_progress_rows(session)
        print("   [OK] User progress initialized (Topic 1 theory unlocked)")

        print("[INFO] Seed complete!")


if __name__ == "__main__":
    asyncio.run(seed())
