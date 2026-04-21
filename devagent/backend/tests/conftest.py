"""
Stub out packages that are not installed in the test environment.
This must run before any module that imports them.
"""
import sys
import types

if "ollama" not in sys.modules:
    _stub = types.ModuleType("ollama")
    _stub.embeddings = None  # replaced by mocks in individual tests
    sys.modules["ollama"] = _stub

if "dotenv" not in sys.modules:
    _dotenv_stub = types.ModuleType("dotenv")
    _dotenv_stub.load_dotenv = lambda *a, **kw: None
    sys.modules["dotenv"] = _dotenv_stub

if "github" not in sys.modules:
    _github_stub = types.ModuleType("github")

    class _FakeGithub:
        def __init__(self, *a, **kw):
            pass

    class _FakeGithubException(Exception):
        pass

    _github_stub.Github = _FakeGithub
    _github_stub.GithubException = _FakeGithubException
    sys.modules["github"] = _github_stub
    _google = types.ModuleType("google")
    _genai = types.ModuleType("google.genai")
    _genai_types = types.ModuleType("google.genai.types")

    class _FakeClient:
        def __init__(self, *a, **kw):
            pass

    _genai.Client = _FakeClient
    _genai.types = _genai_types
    _google.genai = _genai
    sys.modules["google"] = _google
    sys.modules["google.genai"] = _genai
    sys.modules["google.genai.types"] = _genai_types

if "chromadb" not in sys.modules:
    _chroma = types.ModuleType("chromadb")

    class _FakeCollection:
        def __init__(self):
            self._data = {}
        def upsert(self, ids, embeddings, documents, metadatas):
            for i, id_ in enumerate(ids):
                self._data[id_] = {"embedding": embeddings[i], "document": documents[i], "metadata": metadatas[i]}
        def query(self, query_embeddings, n_results, include):
            return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}
        def get(self, where=None, include=None):
            return {"ids": [], "metadatas": []}
        def delete(self, ids):
            for id_ in ids:
                self._data.pop(id_, None)

    class _FakePersistentClient:
        def __init__(self, path=None):
            self._cols = {}
        def get_or_create_collection(self, name, metadata=None):
            if name not in self._cols:
                self._cols[name] = _FakeCollection()
            return self._cols[name]

    _chroma.PersistentClient = _FakePersistentClient
    sys.modules["chromadb"] = _chroma

if "neo4j" not in sys.modules:
    _neo4j = types.ModuleType("neo4j")

    class _FakeRecord:
        def __init__(self, data): self._data = data
        def __getitem__(self, key): return self._data.get(key)

    class _FakeResult:
        def __init__(self): pass
        def __iter__(self): return iter([])

    class _FakeSession:
        def run(self, query, **params): return _FakeResult()
        def __enter__(self): return self
        def __exit__(self, *a): pass

    class _FakeDriver:
        def session(self): return _FakeSession()
        def close(self): pass

    class _FakeGraphDatabase:
        @staticmethod
        def driver(uri, auth=None): return _FakeDriver()

    _neo4j.GraphDatabase = _FakeGraphDatabase
    sys.modules["neo4j"] = _neo4j
