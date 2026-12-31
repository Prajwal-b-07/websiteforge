"""
Configurable Embedding Service for WebsiteForge Shared AI Knowledge Base.
Supports Google GenAI embeddings (`text-embedding-004`) when quota is available,
with a deterministic 128-dim L2-normalized hashed n-gram embedding fallback (`local_hash_tfidf`).
"""

import asyncio
import hashlib
import logging
import math
import re
from typing import Optional

from google import genai

from app.config import settings

logger = logging.getLogger(__name__)

LOCAL_DIM = 128


def _local_hash_embedding(text: str, dim: int = LOCAL_DIM) -> list[float]:
    """Deterministic L2-normalized feature-hashing embedding over unigrams & bigrams."""
    tokens = re.findall(r"[a-z0-9_#\-]{2,}", text.lower())
    if not tokens:
        return [0.0] * dim

    vec = [0.0] * dim
    bigrams = [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
    for tok in tokens + bigrams:
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(dot / (na * nb))


class EmbeddingService:
    """Generates vector embeddings using configured provider with safe deterministic fallback."""

    def __init__(self, provider: Optional[str] = None, model: Optional[str] = None):
        self.provider = (provider or settings.EMBEDDING_PROVIDER or "auto").lower()
        self.model = model or settings.EMBEDDING_MODEL or "text-embedding-004"
        self._client = (
            genai.Client(api_key=settings.GEMINI_API_KEY)
            if settings.GEMINI_API_KEY and self.provider in ("auto", "gemini")
            else None
        )

    async def embed_text(self, text: str) -> tuple[list[float], str, str]:
        """Returns (vector, provider_used, model_used)."""
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Cannot generate embedding for empty text.")

        if self.provider in ("auto", "gemini") and self._client is not None:
            try:
                def _invoke():
                    return self._client.models.embed_content(
                        model=self.model,
                        contents=cleaned[:8000],
                    )

                res = await asyncio.wait_for(asyncio.to_thread(_invoke), timeout=12.0)
                embeddings = getattr(res, "embeddings", None)
                if embeddings and len(embeddings) > 0:
                    vals = list(embeddings[0].values)
                    if vals:
                        return vals, "gemini", self.model
            except Exception as exc:
                if self.provider == "gemini":
                    raise RuntimeError(f"Gemini embedding failed: {exc}") from exc
                logger.info("Gemini embedding unavailable (%s); using local_hash_tfidf fallback.", exc)

        return _local_hash_embedding(cleaned), "local_hash_tfidf", f"hash-ngram-{LOCAL_DIM}d"
