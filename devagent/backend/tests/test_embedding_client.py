from models.embedding_client import cosine_similarity
import math
import pytest


def test_identical_vectors():
    v = [1.0, 0.0, 0.0]
    assert cosine_similarity(v, v) == 1.0


def test_orthogonal_vectors():
    a = [1.0, 0.0]
    b = [0.0, 1.0]
    assert cosine_similarity(a, b) == 0.0


def test_zero_vector():
    assert cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0


def test_opposite_vectors():
    a = [1.0, 0.0, 0.0]
    b = [-1.0, 0.0, 0.0]
    assert math.isclose(cosine_similarity(a, b), -1.0)


def test_different_length_vectors():
    with pytest.raises(ValueError):
        cosine_similarity([1.0, 0.0], [1.0, 0.0, 0.0])
