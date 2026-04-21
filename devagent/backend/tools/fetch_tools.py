import urllib.request
import urllib.error
import re

SCHEMAS = [
    {
        "name": "fetch_url",
        "description": "抓取指定 URL 的网页内容，返回纯文本（去除 HTML 标签）",
        "input_schema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "要抓取的 URL"},
                "max_chars": {"type": "integer", "description": "返回的最大字符数，默认 8000"},
            },
            "required": ["url"],
        },
    }
]


async def fetch_url(url: str, max_chars: int = 8000) -> str:
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; DevAgent/1.0)"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            content_type = resp.headers.get("Content-Type", "")
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return f"HTTP 错误 {e.code}：{e.reason}"
    except urllib.error.URLError as e:
        return f"请求失败：{e.reason}"
    except Exception as e:
        return f"错误：{str(e)}"

    # 非 HTML 直接返回（JSON、纯文本等）
    if "html" not in content_type.lower():
        return raw[:max_chars]

    # 去除 script / style 块
    raw = re.sub(r"<(script|style)[^>]*>[\s\S]*?</\1>", "", raw, flags=re.IGNORECASE)
    # 去除所有 HTML 标签
    text = re.sub(r"<[^>]+>", "", raw)
    # 合并空白行
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    return text[:max_chars]
