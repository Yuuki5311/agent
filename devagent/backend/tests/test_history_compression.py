import pytest
from unittest.mock import AsyncMock, patch


@pytest.mark.asyncio
async def test_no_compression_under_threshold():
    """history <= 10 条时不压缩"""
    from agent.loop import _compress_history
    history = [{"role": "user", "content": f"msg {i}"} for i in range(8)]
    result = await _compress_history("test", history)
    assert result == history


@pytest.mark.asyncio
async def test_fallback_on_error():
    """store 抛出异常时 fallback 到最近 40 条"""
    from agent.loop import _compress_history
    with patch("agent.embedding_store.store") as mock_store:
        mock_store.search_history = AsyncMock(side_effect=Exception("error"))
        history = [{"role": "user", "content": f"msg {i}"} for i in range(20)]
        result = await _compress_history("test", history)
        assert result == history[-40:]
