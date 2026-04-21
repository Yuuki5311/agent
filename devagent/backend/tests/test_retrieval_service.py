import asyncio
from unittest.mock import AsyncMock, MagicMock
from retrieval.service import RetrievalService

def _make_backend(search_results=None):
    b = MagicMock()
    b.index = AsyncMock(return_value=5)
    b.search = AsyncMock(return_value=search_results or [])
    b.add = AsyncMock()
    b.traverse = AsyncMock(return_value=[])
    return b

def test_index_sums_backends():
    b1 = _make_backend()
    b2 = _make_backend()
    svc = RetrievalService([b1, b2])
    assert asyncio.run(svc.index("/ws", "/ws")) == 10

def test_search_filters_below_threshold():
    b = _make_backend([
        {"content": "good", "score": 0.8, "metadata": {}},
        {"content": "bad",  "score": 0.3, "metadata": {}},
    ])
    svc = RetrievalService([b])
    results = asyncio.run(svc.search("/ws", "q", ["code"], k=3))
    assert len(results["code"]) == 1
    assert results["code"][0]["content"] == "good"

def test_search_limits_to_k():
    items = [{"content": str(i), "score": 1.0 - i * 0.01, "metadata": {}} for i in range(10)]
    b = _make_backend(items)
    svc = RetrievalService([b])
    results = asyncio.run(svc.search("/ws", "q", ["code"], k=3))
    assert len(results["code"]) == 3

def test_add_calls_all_backends():
    b1 = _make_backend()
    b2 = _make_backend()
    svc = RetrievalService([b1, b2])
    asyncio.run(svc.add("/ws", "history", "text", {"source": "auto"}))
    b1.add.assert_called_once_with("/ws", "history", "text", {"source": "auto"})
    b2.add.assert_called_once_with("/ws", "history", "text", {"source": "auto"})

def test_traverse_merges_backends():
    b1 = _make_backend()
    b1.traverse = AsyncMock(return_value=[
        {"relationship": "defines", "type": "Function", "name": "foo", "file": "a.py"}
    ])
    b2 = _make_backend()
    b2.traverse = AsyncMock(return_value=[])
    svc = RetrievalService([b1, b2])
    results = asyncio.run(svc.traverse("/ws", "a.py"))
    assert len(results) == 1
    assert results[0]["name"] == "foo"

def test_record_task_calls_all_backends():
    b1 = _make_backend()
    b1.record_task = AsyncMock(return_value=None)
    b2 = _make_backend()
    b2.record_task = AsyncMock(return_value=None)
    svc = RetrievalService([b1, b2])
    asyncio.run(svc.record_task("/ws", "t1", "instr", ["a.py"], True, 1.0))
    b1.record_task.assert_called_once()
    b2.record_task.assert_called_once()

def test_get_file_history_merges_backends():
    b1 = _make_backend()
    b1.get_file_history = AsyncMock(return_value=[
        {"instruction": "add login", "timestamp": 1700000000.0, "success": True}
    ])
    b2 = _make_backend()
    b2.get_file_history = AsyncMock(return_value=[])
    svc = RetrievalService([b1, b2])
    result = asyncio.run(svc.get_file_history("/ws", "a.py"))
    assert len(result) == 1
    assert result[0]["instruction"] == "add login"
