import json
import re
import uuid
from models.ollama_client import call_ollama

DECOMPOSE_PROMPT = """你是一个任务规划助手。将用户的目标拆解为 3-6 个具体可执行的子任务。

要求：
- 每个子任务必须是独立、具体、可执行的操作
- 按执行顺序排列
- 只返回 JSON 数组，不要其他内容

格式：
[
  {{"title": "子任务描述"}},
  ...
]

用户目标：{goal}"""


async def decompose_goal(goal: str) -> list[dict]:
    """
    将目标拆解为子任务列表。
    返回格式：[{"id": str, "title": str, "status": "pending"}]
    """
    prompt = DECOMPOSE_PROMPT.format(goal=goal)
    messages = [{"role": "user", "content": prompt}]

    try:
        response = await call_ollama(messages)

        content = response.get("content", "")
        # 用正则提取第一个完整 JSON 数组，比 find/rfind 更可靠
        match = re.search(r'\[.*?\]', content, re.DOTALL)
        if not match:
            return _fallback_tasks(goal)

        tasks_raw = json.loads(match.group())
        return [
            {"id": str(uuid.uuid4()), "title": t["title"], "status": "pending"}
            for t in tasks_raw
            if "title" in t
        ]
    except Exception:
        return _fallback_tasks(goal)


def _fallback_tasks(goal: str) -> list[dict]:
    """解析失败时返回单任务。"""
    return [{"id": str(uuid.uuid4()), "title": goal, "status": "pending"}]
