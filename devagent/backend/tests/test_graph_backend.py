import asyncio
from retrieval.graph_backend import GraphBackend

def test_graph_backend_index_returns_zero():
    b = GraphBackend()
    assert asyncio.run(b.index("/ws", "/nonexistent")) == 0

def test_graph_backend_search_returns_empty():
    b = GraphBackend()
    assert asyncio.run(b.search("/ws", "query", "code", 3)) == []

def test_graph_backend_add_is_noop():
    b = GraphBackend()
    asyncio.run(b.add("/ws", "history", "text", {}))

def test_graph_backend_traverse_returns_list():
    b = GraphBackend()
    result = asyncio.run(b.traverse("/ws", "src/auth.py"))
    assert isinstance(result, list)

def test_graph_backend_record_task_is_noop_without_files():
    b = GraphBackend()
    # empty modified_files → no write, no exception
    asyncio.run(b.record_task("/ws", "task-1", "instruction", [], True, 1.0))

def test_graph_backend_record_task_with_files():
    b = GraphBackend()
    asyncio.run(b.record_task("/ws", "task-1", "add login", ["/ws/src/auth.py"], True, 1700000000.0))

def test_graph_backend_get_file_history_returns_list():
    b = GraphBackend()
    result = asyncio.run(b.get_file_history("/ws", "/ws/src/auth.py"))
    assert isinstance(result, list)
