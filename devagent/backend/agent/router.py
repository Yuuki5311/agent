import os

COMPLEX_KEYWORDS = ["架构", "重构", "为什么", "分析", "设计", "优化", "原理", "explain", "why", "architect"]
CODE_KEYWORDS = ["创建", "实现", "编写", "create", "implement", "write", "code", "function", "class"]


def _available_cloud_model() -> str | None:
    if os.getenv("GEMINI_API_KEY") and os.getenv("GEMINI_API_KEY") != "your-gemini-key-here":
        try:
            from models.gemini_client import _quota_exhausted
            if _quota_exhausted:
                return None
        except ImportError:
            pass
        return "gemini"
    return None


def _available_deepseek() -> str | None:
    if os.getenv("DEEPSEEK_API_KEY") and os.getenv("DEEPSEEK_API_KEY") != "your-deepseek-key-here":
        try:
            from models.deepseek_client import _quota_exhausted
            if _quota_exhausted:
                return None
        except ImportError:
            pass
        return "deepseek"
    return None


def select_model(message: str, tool_count: int = 0, force: str = None) -> str:
    """返回 'deepseek' | 'gemini' | 'ollama'。默认优先 DeepSeek。"""
    if force in ("gemini", "ollama", "deepseek"):
        return force

    deepseek = _available_deepseek()
    gemini = _available_cloud_model()

    if deepseek:
        return deepseek
    if gemini:
        return gemini
    return "ollama"

