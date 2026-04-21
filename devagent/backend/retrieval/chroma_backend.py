import hashlib
import os
from typing import Any

import chromadb

from models.embedding_client import embed
from retrieval.base import AbstractBackend
from tools.file_tools import SKIP_DIRS, TEXT_EXTENSIONS

_CHROMA_PATH = os.path.join(os.path.dirname(__file__), "..", "chroma_data")


def _ws_prefix(workspace: str) -> str:
    return hashlib.md5(workspace.encode()).hexdigest()[:8]


def _col_name(workspace: str, collection: str) -> str:
    return f"{_ws_prefix(workspace)}_{collection}"


class ChromaBackend(AbstractBackend):
    def __init__(self):
        self._client = chromadb.PersistentClient(path=_CHROMA_PATH)

    def _col(self, workspace: str, collection: str):
        return self._client.get_or_create_collection(
            name=_col_name(workspace, collection),
            metadata={"hnsw:space": "cosine"},
        )

    async def index(self, workspace: str, path: str) -> int:
        col = self._col(workspace, "code")
        doc_col = self._col(workspace, "docs")
        count = 0

        for root, dirs, files in os.walk(path):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            for filename in files:
                ext = os.path.splitext(filename)[1].lower()
                if ext not in TEXT_EXTENSIONS:
                    continue
                filepath = os.path.join(root, filename)
                try:
                    mtime = os.path.getmtime(filepath)
                    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                        source = f.read()
                except OSError:
                    continue

                target_col = doc_col if ext in {".md", ".txt", ".rst"} else col
                existing = target_col.get(where={"file": filepath}, include=["metadatas"])
                if existing["ids"] and existing["metadatas"] and existing["metadatas"][0].get("mtime") == mtime:
                    continue

                if existing["ids"]:
                    target_col.delete(ids=existing["ids"])

                chunks = _split_python(source, filepath) if ext == ".py" else _split_sliding_window(source, filepath)

                for chunk in chunks:
                    vector = await embed(chunk["content"])
                    chunk_id = f"{filepath}:{chunk['start_line']}:{chunk['end_line']}"
                    target_col.upsert(
                        ids=[chunk_id],
                        embeddings=[vector],
                        documents=[chunk["content"]],
                        metadatas=[{
                            "file": filepath,
                            "start_line": chunk["start_line"],
                            "end_line": chunk["end_line"],
                            "mtime": mtime,
                        }],
                    )
                    count += 1

        return count

    async def search(self, workspace: str, query: str, collection: str, k: int) -> list[dict[str, Any]]:
        col = self._col(workspace, collection)
        query_vec = await embed(query)
        results = col.query(
            query_embeddings=[query_vec],
            n_results=k,
            include=["documents", "metadatas", "distances"],
        )
        ids = results.get("ids", [[]])[0]
        if not ids:
            return []
        out = []
        for doc, meta, dist in zip(results["documents"][0], results["metadatas"][0], results["distances"][0]):
            out.append({"content": doc, "score": 1.0 - dist, "metadata": meta})
        return out

    async def add(self, workspace: str, collection: str, text: str, metadata: dict[str, Any]) -> None:
        import time
        col = self._col(workspace, collection)
        vector = await embed(text)
        chunk_id = f"{collection}:{int(time.time() * 1000)}"
        col.upsert(
            ids=[chunk_id],
            embeddings=[vector],
            documents=[text],
            metadatas=[metadata],
        )

    async def traverse(self, workspace: str, node_id: str) -> list[dict[str, Any]]:
        """No-op: Chroma does not support graph traversal. Returns empty list."""
        return []

    async def record_task(
        self,
        workspace: str,
        task_id: str,
        instruction: str,
        modified_files: list[str],
        success: bool,
        timestamp: float,
    ) -> None:
        """No-op: Chroma does not support graph operations."""
        pass

    async def get_file_history(
        self,
        workspace: str,
        filepath: str,
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        """No-op: Chroma does not support graph operations. Returns empty list."""
        return []


def _split_python(source: str, filepath: str) -> list[dict]:
    import ast
    lines = source.splitlines()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return _split_sliding_window(source, filepath)
    top_level = [
        n for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and getattr(n, "col_offset", None) == 0
    ]
    if not top_level:
        return _split_sliding_window(source, filepath)
    return [
        {"file": filepath, "start_line": n.lineno, "end_line": n.end_lineno,
         "content": "\n".join(lines[n.lineno - 1:n.end_lineno])}
        for n in top_level
    ]


def _split_sliding_window(source: str, filepath: str, window: int = 50, step: int = 25) -> list[dict]:
    lines = source.splitlines()
    if not lines:
        return []
    chunks, start = [], 0
    while start < len(lines):
        end = min(start + window, len(lines))
        chunks.append({"file": filepath, "start_line": start + 1, "end_line": end,
                        "content": "\n".join(lines[start:end])})
        if end == len(lines):
            break
        start += step
    return chunks
