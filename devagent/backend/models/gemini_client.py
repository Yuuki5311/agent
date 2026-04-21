import os
import asyncio
import time
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()

_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
_MODEL = "gemini-2.0-flash"
_quota_exhausted = False
_quota_exhausted_at: float = 0
_QUOTA_RETRY_INTERVAL = 3600  # 1小时后重试 Gemini


def _convert_tools(schemas: list) -> list[types.Tool]:
    """将统一 tool schema 转换为 Gemini 格式。"""
    declarations = [
        types.FunctionDeclaration(
            name=s["name"],
            description=s["description"],
            parameters=s["input_schema"],
        )
        for s in schemas
    ]
    return [types.Tool(function_declarations=declarations)]


def _convert_messages(messages: list) -> list[types.Content]:
    """将统一消息格式转换为 Gemini contents 格式。"""
    contents = []
    for msg in messages:
        role = msg["role"]
        # tool 结果 → user；assistant 工具调用 → model；其余按原角色
        if role == "tool":
            gemini_role = "user"
            text = f"[工具结果] {msg.get('content', '')}"
        elif role == "assistant":
            gemini_role = "model"
            # assistant 消息可能只有 tool_calls 没有 content，补充描述避免空消息
            tool_calls = msg.get("tool_calls", [])
            content = msg.get("content") or ""
            if tool_calls and not content:
                names = ", ".join(tc["function"]["name"] for tc in tool_calls)
                text = f"[调用工具: {names}]"
            else:
                text = content
        elif role == "model":
            gemini_role = "model"
            content = msg.get("content") or ""
            text = content if content else "[处理中]"
        else:
            gemini_role = "user"
            content = msg.get("content") or ""
            text = str(content) if not isinstance(content, str) else content

        # 跳过空消息，避免 Gemini API 报错
        if not text.strip():
            continue
        contents.append(types.Content(role=gemini_role, parts=[types.Part(text=text)]))

    # Gemini 要求首条必须是 user，尾条必须是 user
    if contents and contents[-1].role != "user":
        contents.append(types.Content(role="user", parts=[types.Part(text="请继续")]))

    return contents


async def call_gemini(messages: list, tools: list = [], system: str = None) -> dict:
    """
    调用 Gemini Flash API。
    返回格式与 claude_client 统一：
    {"type": "text"|"tool_use", "content": ..., "tool_call": dict|None}
    """
    global _quota_exhausted, _quota_exhausted_at
    config_kwargs = {}

    # 额度耗尽超过重试间隔后，重置标志尝试恢复
    if _quota_exhausted and (time.time() - _quota_exhausted_at) > _QUOTA_RETRY_INTERVAL:
        _quota_exhausted = False

    if _quota_exhausted:
        raise Exception("Gemini quota exhausted")
    if tools:
        config_kwargs["tools"] = _convert_tools(tools)
    if system:
        config_kwargs["system_instruction"] = system

    kwargs = {
        "model": _MODEL,
        "contents": _convert_messages(messages),
    }
    if config_kwargs:
        kwargs["config"] = types.GenerateContentConfig(**config_kwargs)

    try:
        response = await asyncio.get_event_loop().run_in_executor(
            None, lambda: _client.models.generate_content(**kwargs)
        )
    except Exception as e:
        err = str(e).lower()
        if "quota" in err or "429" in err or "resource_exhausted" in err or "insufficient credits" in err:
            _quota_exhausted = True
            _quota_exhausted_at = time.time()
        raise

    candidates = response.candidates
    if not candidates or not candidates[0].content or not candidates[0].content.parts:
        return {"type": "text", "content": "（模型未返回内容）", "tool_call": None}

    part = candidates[0].content.parts[0]

    # 模型要调用工具
    if hasattr(part, "function_call") and part.function_call:
        fc = part.function_call
        return {
            "type": "tool_use",
            "content": response,
            "tool_call": {
                "name": fc.name,
                "id": fc.name,
                "input": dict(fc.args),
            },
        }

    # 模型直接回答
    return {"type": "text", "content": part.text, "tool_call": None}

