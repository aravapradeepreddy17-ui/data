import hashlib
import math
import re
from typing import List, Tuple

from app.core.config import get_settings
from app.core.logging import logger

EMBEDDING_DIM = 768


def _deterministic_hash_embedding(text: str, dim: int = EMBEDDING_DIM) -> List[float]:
    vec = [0.0] * dim
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    if not tokens:
        vec[0] = 1.0
        return vec

    for tok in tokens:
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] % 2 == 0) else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


def embed_texts(texts: List[str]) -> Tuple[List[List[float]], str]:
    if not texts:
        return [], "local_hash"
    settings = get_settings()
    if settings.gemini_configured:
        try:
            from google import genai

            client = genai.Client(api_key=settings.GEMINI_API_KEY)
            resp = client.models.embed_content(
                model=settings.GEMINI_EMBEDDING_MODEL,
                contents=texts,
            )
            vectors = [list(emb.values) for emb in resp.embeddings]
            if len(vectors) == len(texts):
                return vectors, "gemini"
        except Exception as exc:
            logger.warning("Gemini embedding failed, falling back to local hash embedding: %s", type(exc).__name__)

    return [_deterministic_hash_embedding(t) for t in texts], "local_hash"
