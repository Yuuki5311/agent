import ast as _ast
import os
from typing import Any

from retrieval.base import AbstractBackend
from tools.file_tools import SKIP_DIRS


def _ast_top_level(tree) -> list:
    return [
        n for n in _ast.walk(tree)
        if isinstance(n, (_ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef))
        and getattr(n, "col_offset", None) == 0
    ]


class GraphBackend(AbstractBackend):
    """Neo4j knowledge graph backend."""

    def __init__(self):
        self._driver = None

    def _get_driver(self):
        if self._driver is None:
            from neo4j import GraphDatabase
            uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
            user = os.getenv("NEO4J_USER", "neo4j")
            password = os.getenv("NEO4J_PASSWORD", "devagent123")
            self._driver = GraphDatabase.driver(uri, auth=(user, password))
        return self._driver

    async def index(self, workspace: str, path: str) -> int:
        driver = self._get_driver()
        count = 0

        for root, dirs, files in os.walk(path):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            for filename in files:
                if not filename.endswith(".py"):
                    continue
                filepath = os.path.join(root, filename)
                try:
                    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                        source = f.read()
                    tree = _ast.parse(source)
                except (OSError, SyntaxError):
                    continue

                with driver.session() as session:
                    session.run(
                        "MERGE (f:File {path: $path, workspace: $ws})",
                        path=filepath, ws=workspace
                    )
                    for node in _ast.walk(tree):
                        if isinstance(node, _ast.Import):
                            for alias in node.names:
                                session.run(
                                    "MERGE (m:Module {name: $name, workspace: $ws}) "
                                    "WITH m MATCH (f:File {path: $path, workspace: $ws}) "
                                    "MERGE (f)-[:IMPORTS]->(m)",
                                    name=alias.name, ws=workspace, path=filepath
                                )
                        elif isinstance(node, _ast.ImportFrom) and node.module:
                            session.run(
                                "MERGE (m:Module {name: $name, workspace: $ws}) "
                                "WITH m MATCH (f:File {path: $path, workspace: $ws}) "
                                "MERGE (f)-[:IMPORTS]->(m)",
                                name=node.module, ws=workspace, path=filepath
                            )

                    for node in _ast_top_level(tree):
                        if isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                            session.run(
                                "MERGE (fn:Function {name: $name, file: $file, workspace: $ws}) "
                                "SET fn.start_line = $sl, fn.end_line = $el "
                                "WITH fn MATCH (f:File {path: $file, workspace: $ws}) "
                                "MERGE (f)-[:DEFINES]->(fn)",
                                name=node.name, file=filepath, ws=workspace,
                                sl=node.lineno, el=node.end_lineno
                            )
                        elif isinstance(node, _ast.ClassDef):
                            session.run(
                                "MERGE (c:Class {name: $name, file: $file, workspace: $ws}) "
                                "SET c.start_line = $sl, c.end_line = $el "
                                "WITH c MATCH (f:File {path: $file, workspace: $ws}) "
                                "MERGE (f)-[:DEFINES]->(c)",
                                name=node.name, file=filepath, ws=workspace,
                                sl=node.lineno, el=node.end_lineno
                            )
                            for base in node.bases:
                                if isinstance(base, _ast.Name):
                                    session.run(
                                        "MERGE (p:Class {name: $parent, workspace: $ws}) "
                                        "WITH p MERGE (c:Class {name: $child, workspace: $ws}) "
                                        "MERGE (c)-[:INHERITS]->(p)",
                                        parent=base.id, child=node.name, ws=workspace
                                    )
                count += 1

        return count

    async def search(self, workspace: str, query: str, collection: str, k: int) -> list[dict[str, Any]]:
        """Keyword match on function/class names."""
        driver = self._get_driver()
        results = []
        with driver.session() as session:
            records = session.run(
                "MATCH (n) WHERE (n:Function OR n:Class) "
                "AND n.workspace = $ws AND toLower(n.name) CONTAINS toLower($q) "
                "RETURN n.name AS name, n.file AS file, n.start_line AS sl, "
                "n.end_line AS el, labels(n)[0] AS type LIMIT $k",
                ws=workspace, q=query, k=k
            )
            for r in records:
                results.append({
                    "content": f"{r['type']}: {r['name']} in {r['file']}:{r['sl']}-{r['el']}",
                    "score": 0.6,
                    "metadata": {"file": r["file"], "name": r["name"],
                                 "start_line": r["sl"], "end_line": r["el"]},
                })
        return results

    async def add(self, workspace: str, collection: str, text: str, metadata: dict[str, Any]) -> None:
        pass  # Graph is built from code structure only

    async def traverse(self, workspace: str, node_id: str) -> list[dict[str, Any]]:
        """Return structural relationships for a file path."""
        driver = self._get_driver()
        results = []
        with driver.session() as session:
            records = session.run(
                "MATCH (f:File {path: $path, workspace: $ws})-[:DEFINES]->(n) "
                "RETURN labels(n)[0] AS type, n.name AS name, "
                "n.start_line AS sl, n.end_line AS el",
                path=node_id, ws=workspace
            )
            for r in records:
                results.append({"relationship": "defines", "type": r["type"],
                                 "name": r["name"], "file": node_id,
                                 "start_line": r["sl"], "end_line": r["el"]})

            records = session.run(
                "MATCH (f:File {path: $path, workspace: $ws})-[:IMPORTS]->(m:Module) "
                "RETURN m.name AS name",
                path=node_id, ws=workspace
            )
            for r in records:
                results.append({"relationship": "imports", "type": "Module",
                                 "name": r["name"], "file": node_id})

            # Derive module name from file path for reverse lookup
            rel_path = node_id.replace(os.sep, ".")
            if rel_path.endswith(".py"):
                rel_path = rel_path[:-3]
            records = session.run(
                "MATCH (f:File {workspace: $ws})-[:IMPORTS]->(m:Module {name: $mod, workspace: $ws}) "
                "RETURN f.path AS path",
                ws=workspace, mod=rel_path
            )
            for r in records:
                results.append({"relationship": "imported_by", "type": "File",
                                 "name": r["path"], "file": r["path"]})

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
        """Record a task and its modified files in the Neo4j knowledge graph."""
        if not modified_files:
            return
        driver = self._get_driver()
        with driver.session() as session:
            session.run(
                "CREATE (t:Task {id: $id, instruction: $instr, "
                "timestamp: $ts, success: $ok, workspace: $ws})",
                id=task_id, instr=instruction, ts=timestamp,
                ok=success, ws=workspace,
            )
            for filepath in modified_files:
                session.run(
                    "MERGE (f:File {path: $path, workspace: $ws}) "
                    "WITH f MATCH (t:Task {id: $id, workspace: $ws}) "
                    "MERGE (t)-[:MODIFIED]->(f)",
                    path=filepath, ws=workspace, id=task_id,
                )

    async def get_file_history(
        self,
        workspace: str,
        filepath: str,
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        """Return recent modification history for a file, ordered by timestamp desc."""
        driver = self._get_driver()
        results = []
        with driver.session() as session:
            records = session.run(
                "MATCH (t:Task {workspace: $ws})-[:MODIFIED]->"
                "(:File {path: $path, workspace: $ws}) "
                "RETURN t.instruction AS instruction, t.timestamp AS timestamp, "
                "t.success AS success "
                "ORDER BY t.timestamp DESC LIMIT $limit",
                ws=workspace, path=filepath, limit=limit,
            )
            for r in records:
                results.append({
                    "instruction": r["instruction"],
                    "timestamp": r["timestamp"],
                    "success": r["success"],
                })
        return results
