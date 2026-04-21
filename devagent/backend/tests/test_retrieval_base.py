import pytest
from retrieval.base import AbstractBackend

def test_abstract_backend_cannot_be_instantiated():
    with pytest.raises(TypeError):
        AbstractBackend()

def test_abstract_backend_has_traverse():
    assert hasattr(AbstractBackend, "traverse")

def test_abstract_backend_has_record_task():
    assert hasattr(AbstractBackend, "record_task")

def test_abstract_backend_has_get_file_history():
    assert hasattr(AbstractBackend, "get_file_history")
