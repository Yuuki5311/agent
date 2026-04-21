from typing import Any
from retrieval.base import AbstractBackend

SCORE_THRESHOLD = 0.5


class RetrievalService:
    def __init__(self, backends: list[AbstractBackend]):
        self._backends = backends

    async def index(self, workspace: str, path: str) -> int:
        total = 0
        for b in self._backends:
            total += await b.index(workspace, path)
        return total

    async def search(
        self,
        workspace: str,
        query: str,
        collections: list[str],
        k: int = 3,
    ) -> dict[str, list[dict[str, Any]]]:
        results: dict[str, list] = {}
        for col in collections:
            col_results: list[dict] = []
            for b in self._backends:
                col_results.extend(await b.search(workspace, query, col, k))
            col_results.sort(key=lambda x: x.get("score", 0), reverse=True)
            results[col] = [r for r in col_results[:k] if r.get("score", 0) >= SCORE_THRESHOLD]
        return results

    async def add(self, workspace: str, collection: str, text: str, metadata: dict[str, Any]) -> None:
        for b in self._backends:
            await b.add(workspace, collection, text, metadata)

    async def traverse(self, workspace: str, node_id: str) -> list[dict[str, Any]]:
        results: list[dict] = []
        for b in self._backends:
            results.extend(await b.traverse(workspace, node_id))
        return results

    async def record_task(
        self,
        workspace: str,
        task_id: str,
        instruction: str,
        modified_files: list[str],
        success: bool,
        timestamp: float,
    ) -> None:
        for b in self._backends:
            await b.record_task(workspace, task_id, instruction, modified_files, success, timestamp)

    async def get_file_history(
        self,
        workspace: str,
        filepath: str,
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        results: list[dict] = []
        for b in self._backends:
            results.extend(await b.get_file_history(workspace, filepath, limit))
        return results
