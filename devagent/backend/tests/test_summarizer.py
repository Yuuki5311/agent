import asyncio
import sys
import types

# stub openai
if "openai" not in sys.modules:
    _openai = types.ModuleType("openai")
    class _FakeAsyncOpenAI:
        def __init__(self, *a, **kw): pass
    _openai.AsyncOpenAI = _FakeAsyncOpenAI
    sys.modules["openai"] = _openai

from unittest.mock import AsyncMock, patch
from agent.summarizer import summarize_experience


def test_summarize_returns_string_on_success():
    async def run():
        with patch("agent.summarizer._call_model", new=AsyncMock(return_value="经验总结内容")):
            result = await summarize_experience("创建登录功能", "已完成，使用JWT")
        assert isinstance(result, str)
        assert len(result) > 0
    asyncio.run(run())


def test_summarize_fallback_on_exception():
    async def run():
        with patch("agent.summarizer._call_model", new=AsyncMock(side_effect=Exception("模型不可用"))):
            result = await summarize_experience("创建登录功能", "已完成，使用JWT")
        assert "创建登录功能" in result
    asyncio.run(run())


def test_summarize_failed_task():
    async def run():
        mock_call = AsyncMock(return_value="失败经验总结")
        with patch("agent.summarizer._call_model", new=mock_call):
            result = await summarize_experience("创建登录功能", "报错：模块未找到", success=False)
        assert isinstance(result, str)
        # 验证 prompt 中包含"任务未完成"标注
        call_args = mock_call.call_args[0][0]
        assert "任务未完成" in call_args
    asyncio.run(run())


def test_fallback_contains_result():
    async def run():
        test_result = "这是一个很长的结果" * 50
        with patch("agent.summarizer._call_model", new=AsyncMock(side_effect=Exception("模型错误"))):
            result = await summarize_experience("测试任务", test_result)
        assert test_result[:200] in result
    asyncio.run(run())


def test_failed_task_fallback_contains_label():
    async def run():
        test_result = "任务执行失败的详细信息"
        with patch("agent.summarizer._call_model", new=AsyncMock(side_effect=Exception("模型错误"))):
            result = await summarize_experience("测试任务", test_result, success=False)
        assert "任务未完成" in result
    asyncio.run(run())


def test_deepseek_fallback_to_ollama():
    """DeepSeek 失败时应 fallback 到 Ollama。"""
    import os
    async def run():
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "fake-key"}):
            with patch("models.deepseek_client.call_deepseek",
                       new=AsyncMock(side_effect=Exception("DeepSeek 不可用"))):
                with patch("models.ollama_client.call_ollama",
                           new=AsyncMock(return_value={"type": "text", "content": "Ollama 的总结"})):
                    # 直接测试 _call_model
                    from agent.summarizer import _call_model
                    result = await _call_model("test prompt")
                assert result == "Ollama 的总结"
    asyncio.run(run())
