"""Tests for EmbeddingStore."""
import asyncio
import pytest
from unittest.mock import patch, AsyncMock

from agent.embedding_store import EmbeddingStore


# ---------------------------------------------------------------------------
# Test 1: search_code returns empty list when ready=False
# ---------------------------------------------------------------------------

def test_search_code_not_ready():
    store = EmbeddingStore()
    assert store.ready is False

    async def _run():
        return await store.search_code("some query")

    result = asyncio.run(_run())
    assert result == []


# ---------------------------------------------------------------------------
# Test 2: search_history returns most relevant messages in original order
# ---------------------------------------------------------------------------

def test_search_history_ranking():
    """
    Mock embed so that:
      - query vector  = [1, 0, 0]
      - msg A vector  = [1, 0, 0]  (identical -> score 1.0)
      - msg B vector  = [0, 1, 0]  (orthogonal -> score 0.0)
      - msg C vector  = [0.5, 0.5, 0] (partial match)

    With k=2 the top-2 by score are A and C.
    They should be returned in their original order: A (idx 0), C (idx 2).
    """
    store = EmbeddingStore()

    history = [
        {"role": "user",      "content": "message A"},   # idx 0
        {"role": "assistant", "content": "message B"},   # idx 1
        {"role": "user",      "content": "message C"},   # idx 2
    ]

    # Map content -> fixed vector
    vector_map = {
        "query":     [1.0, 0.0, 0.0],
        "message A": [1.0, 0.0, 0.0],
        "message B": [0.0, 1.0, 0.0],
        "message C": [0.5, 0.5, 0.0],
    }

    async def fake_embed(text: str) -> list:
        return vector_map.get(text, [0.0, 0.0, 0.0])

    async def _run():
        with patch("agent.embedding_store.embed", side_effect=fake_embed):
            return await store.search_history("query", history, k=2)

    result = asyncio.run(_run())

    assert len(result) == 2
    # Original order preserved: A before C
    assert result[0]["content"] == "message A"
    assert result[1]["content"] == "message C"


# ---------------------------------------------------------------------------
# Test 3: search_history with empty history returns empty list
# ---------------------------------------------------------------------------

def test_search_history_empty():
    store = EmbeddingStore()

    async def _run():
        return await store.search_history("query", [], k=3)

    result = asyncio.run(_run())
    assert result == []


# ---------------------------------------------------------------------------
# Test 4: search_code returns top-k results sorted by score
# ---------------------------------------------------------------------------

def test_search_code_returns_top_k():
    store = EmbeddingStore()
    store.ready = True

    # Manually inject entries
    store._entries = [
        {"file": "a.py", "start_line": 1, "end_line": 5,  "content": "low",  "vector": [0.0, 1.0, 0.0]},
        {"file": "b.py", "start_line": 1, "end_line": 10, "content": "high", "vector": [1.0, 0.0, 0.0]},
        {"file": "c.py", "start_line": 1, "end_line": 3,  "content": "mid",  "vector": [0.7, 0.7, 0.0]},
    ]

    async def fake_embed(text: str) -> list:
        return [1.0, 0.0, 0.0]  # query vector

    async def _run():
        with patch("agent.embedding_store.embed", side_effect=fake_embed):
            return await store.search_code("query", k=2)

    result = asyncio.run(_run())

    assert len(result) == 2
    assert result[0]["content"] == "high"   # score 1.0
    assert result[1]["content"] == "mid"    # score ~0.707
    assert result[0]["score"] > result[1]["score"]
