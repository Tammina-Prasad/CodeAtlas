"""
retriever.py — High-level retrieval interface.

Wraps VectorStore to provide:
  - Contextual search using rewritten queries
  - Confidence score calculation
  - Deduplication across files
"""

from __future__ import annotations
import logging
from collections import defaultdict

from backend.embeddings.vector_store import VectorStore
from backend.chunking.smart_chunker import Chunk
from backend.config import TOP_K, MMR_LAMBDA

logger = logging.getLogger(__name__)


class Retriever:
    """Provides high-level retrieval logic on top of VectorStore."""

    def __init__(self, vector_store: VectorStore) -> None:
        self._store = vector_store

    def retrieve(
        self,
        query: str,
        top_k: int = TOP_K,
    ) -> tuple[list[tuple[Chunk, float]], float]:
        """
        Retrieve top-k relevant chunks for a query.
        Returns (results, confidence_score) where confidence is the
        mean similarity of all retrieved chunks (0–1).
        """
        results = self._store.search(query, top_k=top_k, mmr_lambda=MMR_LAMBDA)

        if not results:
            return [], 0.0

        # Normalize similarity scores from inner product to [0,1]
        confidence = float(sum(s for _, s in results) / len(results))
        confidence = min(max(confidence, 0.0), 1.0)

        logger.debug(
            "Retrieved %d chunks, confidence=%.3f", len(results), confidence
        )
        return results, confidence

    def get_file_chunks(self, file_path: str) -> list[Chunk]:
        """Return all chunks belonging to a specific file."""
        return [c for c in self._store.chunks if c.file_path == file_path]

    def get_all_files(self) -> dict[str, list[Chunk]]:
        """Return a dict mapping file_path → list of chunks."""
        result: dict[str, list[Chunk]] = defaultdict(list)
        for chunk in self._store.chunks:
            result[chunk.file_path].append(chunk)
        return dict(result)
