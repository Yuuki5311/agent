from abc import ABC, abstractmethod
from typing import Any


class AbstractBackend(ABC):
    @abstractmethod
    async def index(self, workspace: str, path: str) -> int:
        """Index workspace files. Returns number of chunks indexed."""

    @abstractmethod
    async def search(self, workspace: str, query: str, collection: str, k: int) -> list[dict[str, Any]]:
        """Search a collection. Returns list of dicts with keys: content, score, metadata."""

    @abstractmethod
    async def add(self, workspace: str, collection: str, text: str, metadata: dict[str, Any]) -> None:
        """Add a single document to a collection."""

    @abstractmethod
    async def traverse(self, workspace: str, node_id: str) -> list[dict[str, Any]]:
        """Return nodes directly related to node_id (e.g. file path).
        Returns list of dicts with keys: type, name, file, relationship."""

    @abstractmethod
    async def record_task(
        self,
        workspace: str,
        task_id: str,
        instruction: str,
        modified_files: list[str],
        success: bool,
        timestamp: float,
    ) -> None:
        """Record a task and its modified files in the knowledge graph."""

    @abstractmethod
    async def get_file_history(
        self,
        workspace: str,
        filepath: str,
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        """Return recent modification history for a file.
        Returns list of dicts with keys: instruction, timestamp, success."""
