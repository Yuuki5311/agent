import sys
import types
import pytest
from unittest.mock import AsyncMock, MagicMock


def _inject_retrieval_service(search_results=None):
    """Inject a fake retrieval module with a mock retrieval_service."""
    mock_svc = MagicMock()
    mock_svc.search = AsyncMock(return_value={"code": search_results or []})
    fake_module = types.ModuleType("retrieval")
    fake_module.retrieval_service = mock_svc
    sys.modules["retrieval"] = fake_module
    return mock_svc


@pytest.mark.asyncio
async def test_semantic_search_not_ready():
    """Without workspace, returns not-ready message."""
    import importlib
    import tools.file_tools
    importlib.reload(tools.file_tools)
    from tools.file_tools import semantic_search
    result = await semantic_search("登录逻辑")
    assert "未就绪" in result


@pytest.mark.asyncio
async def test_semantic_search_returns_results():
    _inject_retrieval_service([
        {"content": "def login(): pass", "score": 0.9,
         "metadata": {"file": "auth.py", "start_line": 1, "end_line": 10}},
    ])
    import importlib
    import tools.file_tools
    importlib.reload(tools.file_tools)
    from tools.file_tools import semantic_search
    result = await semantic_search("登录逻辑", workspace="/ws")
    assert "auth.py" in result
    assert "0.90" in result
