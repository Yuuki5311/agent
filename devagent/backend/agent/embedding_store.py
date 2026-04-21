import ast
import os
from typing import List, Dict, Any

from models.embedding_client import embed, cosine_similarity
from tools.file_tools import SKIP_DIRS, TEXT_EXTENSIONS


class EmbeddingStore:
    def __init__(self):
        self._entries: List[Dict[str, Any]] = []
        self._tool_history: List[Dict[str, Any]] = []  # 工具执行记录
        self.ready: bool = False

    async def index_workspace(self, path: str) -> int:
        self._entries = []
        self.ready = False

        for root, dirs, files in os.walk(path):
            # Prune skip dirs in-place
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]

            for filename in files:
                ext = os.path.splitext(filename)[1].lower()
                if ext not in TEXT_EXTENSIONS:
                    continue

                filepath = os.path.join(root, filename)

                try:
                    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                        source = f.read()
                except OSError:
                    continue

                if ext == ".py":
                    chunks = _split_python(source, filepath)
                else:
                    chunks = _split_sliding_window(source, filepath)

                for chunk in chunks:
                    vector = await embed(chunk["content"])
                    self._entries.append({
                        "file": chunk["file"],
                        "start_line": chunk["start_line"],
                        "end_line": chunk["end_line"],
                        "content": chunk["content"],
                        "vector": vector,
                    })

        self.ready = True
        return len(self._entries)

    async def search_code(self, query: str, k: int = 5) -> List[Dict[str, Any]]:
        if not self.ready:
            return []

        query_vec = await embed(query)
        scored = [
            {
                "file": e["file"],
                "start_line": e["start_line"],
                "end_line": e["end_line"],
                "content": e["content"],
                "score": cosine_similarity(query_vec, e["vector"]),
            }
            for e in self._entries
        ]
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:k]

    async def search_history(self, query: str, history: list, k: int = 6) -> List[Dict[str, Any]]:
        if not history:
            return []

        query_vec = await embed(query)

        scored = []
        for idx, msg in enumerate(history):
            content = msg.get("content", "")
            msg_vec = await embed(content)
            score = cosine_similarity(query_vec, msg_vec)
            scored.append((score, idx, msg))

        scored.sort(key=lambda x: x[0], reverse=True)
        top_k = scored[:k]

        # Restore original order by index
        top_k.sort(key=lambda x: x[1])
        return [msg for _, _, msg in top_k]

    async def add_tool_result(self, tool_name: str, tool_input: dict, result: str) -> None:
        """将工具执行记录向量化存入内存，供后续检索。"""
        text = f"工具: {tool_name}\n输入: {tool_input}\n结果: {result[:500]}"
        vector = await embed(text)
        self._tool_history.append({
            "tool_name": tool_name,
            "tool_input": tool_input,
            "result": result,
            "text": text,
            "vector": vector,
        })

    async def search_tool_history(self, query: str, k: int = 3) -> List[Dict[str, Any]]:
        """检索最相关的工具执行记录。"""
        if not self._tool_history:
            return []
        query_vec = await embed(query)
        scored = [
            {**entry, "score": cosine_similarity(query_vec, entry["vector"])}
            for entry in self._tool_history
        ]
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:k]

    def clear_tool_history(self) -> None:
        """清空工具执行历史（新会话开始时调用）。"""
        self._tool_history = []


def _split_python(source: str, filepath: str) -> List[Dict[str, Any]]:
    """Split a Python file into top-level function/class chunks using AST."""
    chunks = []
    lines = source.splitlines()

    try:
        tree = ast.parse(source)
    except SyntaxError:
        # Fall back to sliding window if parsing fails
        return _split_sliding_window(source, filepath)

    top_level_nodes = [
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and isinstance(getattr(node, "col_offset", None), int)
        and node.col_offset == 0
    ]

    if not top_level_nodes:
        return _split_sliding_window(source, filepath)

    for node in top_level_nodes:
        start = node.lineno  # 1-based
        end = node.end_lineno  # 1-based, inclusive
        chunk_lines = lines[start - 1:end]
        content = "\n".join(chunk_lines)
        chunks.append({
            "file": filepath,
            "start_line": start,
            "end_line": end,
            "content": content,
        })

    return chunks


def _split_sliding_window(source: str, filepath: str, window: int = 50, step: int = 25) -> List[Dict[str, Any]]:
    """Split file content into overlapping windows of `window` lines with `step` stride."""
    lines = source.splitlines()
    if not lines:
        return []

    chunks = []
    start = 0
    while start < len(lines):
        end = min(start + window, len(lines))
        content = "\n".join(lines[start:end])
        chunks.append({
            "file": filepath,
            "start_line": start + 1,   # 1-based
            "end_line": end,            # 1-based inclusive
            "content": content,
        })
        if end == len(lines):
            break
        start += step

    return chunks


# Singleton
store = EmbeddingStore()
