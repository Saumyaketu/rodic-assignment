import hashlib
import math
from functools import lru_cache
from typing import Iterable

import httpx

from app.config import settings


@lru_cache(maxsize=1)
def _get_fastembed_model():
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=settings.embedding_model)


def _normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        return vec
    return [x / norm for x in vec]


def _fit_dim(vec: list[float], dim: int) -> list[float]:
    if len(vec) == dim:
        return _normalize(vec)
    if len(vec) > dim:
        return _normalize(vec[:dim])
    return _normalize(vec + [0.0] * (dim - len(vec)))


def _deterministic_test_embed(text: str, dim: int) -> list[float]:
    """Fast deterministic n-gram hash embedding for offline unit tests."""
    vec = [0.0] * dim
    tokens = text.lower().split()
    for i, tok in enumerate(tokens):
        h = int(hashlib.sha256(tok.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        vec[idx] += 1.0
        if i + 1 < len(tokens):
            bh = int(hashlib.sha256(f"{tok}_{tokens[i+1]}".encode("utf-8")).hexdigest(), 16)
            vec[bh % dim] += 0.7
    return _normalize(vec)


def embed_texts(texts: Iterable[str]) -> list[list[float]]:
    items = [t if t.strip() else "empty" for t in texts]
    if not items:
        return []

    provider = settings.embedding_provider.lower()
    dim = settings.embedding_dim

    if provider == "test":
        return [_deterministic_test_embed(t, dim) for t in items]

    if provider == "ollama":
        out: list[list[float]] = []
        with httpx.Client(timeout=60.0) as client:
            for item in items:
                resp = client.post(
                    f"{settings.ollama_base_url.rstrip('/')}/api/embeddings",
                    json={"model": settings.ollama_embed_model, "prompt": item},
                )
                resp.raise_for_status()
                out.append(_fit_dim(resp.json()["embedding"], dim))
        return out

    if provider == "openai":
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                f"{settings.openai_base_url.rstrip('/')}/embeddings",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={"model": "text-embedding-3-small", "input": items},
            )
            resp.raise_for_status()
            data = sorted(resp.json()["data"], key=lambda x: x["index"])
            return [_fit_dim(d["embedding"], dim) for d in data]

    # Default: fastembed local CPU ONNX
    model = _get_fastembed_model()
    return [_fit_dim(v.tolist(), dim) for v in model.embed(items)]


def embed_query(query: str) -> list[float]:
    return embed_texts([query])[0]
