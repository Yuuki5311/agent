import os
import json
from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()

_client = AsyncOpenAI(
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url="https://api.deepseek.com",
)
_MODEL = "deepseek-chat"
_quota_exhausted = False


def _convert_tools(tools: list) -> list:
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["input_schema"],
            },
        }
        for t in tools
    ]


async def call_deepseek(messages: list, tools: list = [], system: str = None) -> dict:
    global _quota_exhausted

    all_messages = []
    if system:
        all_messages.append({"role": "system", "content": system})
    all_messages.extend(messages)

    kwargs = {"model": _MODEL, "messages": all_messages}
    if tools:
        kwargs["tools"] = _convert_tools(tools)

    try:
        response = await _client.chat.completions.create(**kwargs)
    except Exception as e:
        err = str(e).lower()
        if "quota" in err or "429" in err or "insufficient" in err:
            _quota_exhausted = True
        raise

    msg = response.choices[0].message

    if msg.tool_calls:
        tc = msg.tool_calls[0]
        return {
            "type": "tool_use",
            "content": msg,
            "tool_call": {
                "name": tc.function.name,
                "id": tc.id,
                "input": json.loads(tc.function.arguments),
            },
        }

    return {"type": "text", "content": msg.content or "", "tool_call": None}
