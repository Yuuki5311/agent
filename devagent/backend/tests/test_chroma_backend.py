import asyncio
from unittest.mock import patch, AsyncMock
from retrieval.chroma_backend import ChromaBackend, _ws_prefix, _col_name

def test_ws_prefix_is_8_chars():
    assert len(_ws_prefix("/home/user/myproject")) == 8

def test_col_name_format():
    name = _col_name("/home/user/myproject", "code")
    assert name.endswith("_code")
    assert len(name) == 13  # 8 + 1 + 4

def test_search_returns_empty_when_no_results():
    backend = ChromaBackend()
    async def fake_embed(text):
        return [1.0, 0.0]
    result = asyncio.run(
        _patched_search(backend, fake_embed)
    )
    assert result == []

async def _patched_search(backend, fake_embed):
    with patch("retrieval.chroma_backend.embed", side_effect=fake_embed):
        return await backend.search("/ws", "query", "code", 3)

def test_add_stores_document():
    backend = ChromaBackend()
    async def fake_embed(text):
        return [1.0, 0.0]
    async def _run():
        with patch("retrieval.chroma_backend.embed", side_effect=fake_embed):
            await backend.add("/ws", "history", "some text", {"source": "auto"})
    asyncio.run(_run())

def test_chroma_traverse_returns_empty():
    backend = ChromaBackend()
    result = asyncio.run(backend.traverse("/ws", "src/auth.py"))
    assert result == []

def test_chroma_record_task_is_noop():
    backend = ChromaBackend()
    asyncio.run(backend.record_task("/ws", "task-1", "instruction", ["a.py"], True, 1.0))

def test_chroma_get_file_history_returns_empty():
    backend = ChromaBackend()
    result = asyncio.run(backend.get_file_history("/ws", "a.py"))
    assert result == []
