import os
import re
import ast
import json
import asyncio
import ollama
from dotenv import load_dotenv

load_dotenv()

OLLAMA_MODEL = "qwen2.5:7b"

# 已知支持原生 tool_calls 的模型前缀
_NATIVE_TOOL_MODELS = ("llama3", "mistral", "mixtral", "command-r")


def _supports_native_tools(model: str) -> bool:
    return any(model.lower().startswith(p) for p in _NATIVE_TOOL_MODELS)


def _extract_thinking(content: str) -> tuple[str, str]:
    """提取 <think>...</think> 块，返回 (thinking, 去掉think标签后的content)。"""
    match = re.search(r'<think>([\s\S]*?)</think>', content, re.IGNORECASE)
    if match:
        thinking = match.group(1).strip()
        cleaned = (content[:match.start()] + content[match.end():]).strip()
        return thinking, cleaned
    return "", content


def _try_parse_json_tool_call(content: str, tools: list) -> dict | None:
    """
    尝试从模型输出的文本中解析 JSON 格式的工具调用。
    qwen 等模型会把工具调用输出为 {"name": "...", "arguments": {...}} 格式的文本。
    """
    tool_names = {t["name"] for t in tools}
    # 找出所有 {...} 块，取最后一个能解析且包含工具名的
    # 先用非贪婪模式找嵌套最多两层的 JSON 块，再用贪婪兜底
    candidates = list(re.finditer(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)?\}', content))
    greedy = re.search(r'\{[\s\S]*\}', content)
    if greedy:
        candidates.append(greedy)
    for match in reversed(candidates):
        try:
            data = json.loads(match.group())
        except (json.JSONDecodeError, ValueError):
            try:
                # 模型有时输出单引号 JSON（如 content: 'print("hi")'），json 无法解析
                # ast.literal_eval 支持 Python dict 语法，兼容单引号和混合引号
                data = ast.literal_eval(match.group())
            except (ValueError, SyntaxError):
                continue
        try:
            name = data.get("name") or data.get("tool") or data.get("function")
            args = data.get("arguments") or data.get("parameters") or data.get("input") or {}
            if name and name in tool_names:
                return {"name": name, "id": "ollama-tool", "input": args}
        except AttributeError:
            continue
    return None


async def call_ollama(messages: list, tools: list = [], system: str = None) -> dict:
    """
    调用本地 Ollama 模型。
    返回格式统一为 {"type": "text"|"tool_use", ...}。
    """
    all_messages = messages
    if system:
        all_messages = [{"role": "system", "content": system}] + messages

    kwargs = {
        "model": OLLAMA_MODEL,
        "messages": all_messages,
    }
    # 只对原生支持 tool_calls 的模型传 tools 参数
    # 对 qwen 等模型改用 system prompt 描述工具
    if tools and _supports_native_tools(OLLAMA_MODEL):
        kwargs["tools"] = tools
    elif tools:
        # 把工具描述注入到 system prompt，让模型以 JSON 格式输出工具调用
        tool_desc = "\n".join(
            f'- {t["name"]}: {t["description"]}，参数: {json.dumps(t["input_schema"]["properties"], ensure_ascii=False)}'
            for t in tools
        )
        tool_system = (
            f"{all_messages[0]['content'] if all_messages and all_messages[0]['role'] == 'system' else ''}\n\n"
            f"## 可用工具\n{tool_desc}\n\n"
            f"## 工具调用格式\n"
            f"如果需要调用工具，可以先用 <think>...</think> 写出推理，然后只输出 JSON，不要有其他文字：\n"
            f"<think>推理过程</think>\n"
            f'{{"name": "工具名", "arguments": {{...参数...}}}}'
        )
        if all_messages and all_messages[0]["role"] == "system":
            all_messages = [{"role": "system", "content": tool_system}] + all_messages[1:]
        else:
            all_messages = [{"role": "system", "content": tool_system}] + all_messages
        kwargs["messages"] = all_messages

    response = await asyncio.get_event_loop().run_in_executor(
        None, lambda: ollama.chat(**kwargs)
    )
    msg = response.get("message") if isinstance(response, dict) else getattr(response, "message", None)
    if not msg:
        return {"type": "text", "content": "（模型未返回内容）", "thinking": None, "tool_call": None}

    # 原生 tool_calls
    if msg.get("tool_calls"):
        tool_call = msg["tool_calls"][0]
        return {
            "type": "tool_use",
            "content": msg,
            "tool_call": {
                "name": tool_call["function"]["name"],
                "id": "ollama-tool",
                "input": tool_call["function"]["arguments"],
            },
        }

    content = msg.get("content", "")
    thinking, content = _extract_thinking(content)

    # 尝试从文本中解析 JSON 工具调用（qwen 等模型的输出方式）
    if tools:
        parsed = _try_parse_json_tool_call(content, tools)
        if parsed:
            return {
                "type": "tool_use",
                "thinking": thinking or None,
                "content": msg,
                "tool_call": parsed,
            }

    return {"type": "text", "content": content, "thinking": thinking or None, "tool_call": None}
