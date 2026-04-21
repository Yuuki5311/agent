import asyncio
import logging
import os

_PROMPT_TEMPLATE = """你是一个经验提炼助手。根据以下任务和执行结果，提炼出对未来类似任务有帮助的经验。

要求：
- 描述遇到了什么问题或挑战
- 描述用了什么方案或思路解决
- 列出需要注意的事项
- 100字以内，简洁

任务：{instruction}
{status_label}结果：{result}"""


async def _call_model(prompt: str) -> str:
    """优先 DeepSeek，fallback Ollama。"""
    if os.getenv("DEEPSEEK_API_KEY"):
        try:
            from models.deepseek_client import call_deepseek
            resp = await asyncio.wait_for(
                call_deepseek([{"role": "user", "content": prompt}], tools=[], system=None),
                timeout=30,
            )
            if resp.get("type") == "text":
                return resp["content"]
        except Exception as e:
            logging.warning("DeepSeek call failed, falling back to Ollama: %s", e)

    from models.ollama_client import call_ollama
    resp = await asyncio.wait_for(
        call_ollama([{"role": "user", "content": prompt}], tools=[], system=None),
        timeout=30,
    )
    if resp.get("type") == "text":
        return resp["content"]
    raise RuntimeError("模型返回非文本响应")


async def summarize_experience(instruction: str, result: str, success: bool = True) -> str:
    """
    调用模型提炼任务经验。
    失败时 fallback 返回原始摘要，不抛异常。
    """
    status_label = "" if success else "（任务未完成）"
    prompt = _PROMPT_TEMPLATE.format(
        instruction=instruction,
        status_label=status_label,
        result=result[:1000],
    )
    try:
        return await _call_model(prompt)
    except Exception:
        return f"任务: {instruction}\n{status_label}结果: {result[:200]}"
