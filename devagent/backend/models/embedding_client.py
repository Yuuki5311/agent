import asyncio
import math
import ollama


async def embed(text: str) -> list[float]:
    """Generate an embedding vector for the given text using nomic-embed-text."""
    try:
        response = await asyncio.get_event_loop().run_in_executor(
            None, lambda: ollama.embeddings(model="nomic-embed-text", prompt=text)
        )
        embedding = response.get("embedding") if isinstance(response, dict) else getattr(response, "embedding", None)
        if embedding is None:
            raise RuntimeError("Ollama returned no embedding")
        return embedding
    except Exception as e:
        raise RuntimeError("请先运行 ollama pull nomic-embed-text") from e


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two vectors. Returns 0.0 for zero vectors."""
    if len(a) != len(b):
        raise ValueError(f"Vector length mismatch: {len(a)} vs {len(b)}")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if math.isclose(norm_a * norm_b, 0.0):
        return 0.0
    return dot / (norm_a * norm_b)
