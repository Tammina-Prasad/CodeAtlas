"""
vector_store.py — FAISS-backed vector store using sentence-transformers embeddings.

Responsibilities:
  - Embed chunks locally using sentence-transformers (all-MiniLM-L6-v2) — 100% FREE
  - Store/load FAISS index from disk
  - Provide similarity search with MMR diversity re-ranking
"""

from __future__ import annotations
import json
import os
import tempfile
import zipfile
import logging
from pathlib import Path
from typing import Optional

import numpy as np

from backend.config import (
    EMBEDDING_MODEL,
    EMBEDDING_DIMENSION,
    VECTOR_STORE_PATH,
    METADATA_PATH,
    TOP_K,
)
from backend.chunking.smart_chunker import Chunk

logger = logging.getLogger(__name__)

# Batch size for sentence-transformers (can be higher since it runs locally)
_EMBED_BATCH_SIZE = 64


class VectorStore:
    """FAISS vector store with local sentence-transformers embeddings."""

    def __init__(self) -> None:
        # Lazy-load: model is only downloaded/loaded when first used
        self._model: Optional[SentenceTransformer] = None
        self._index: Optional[faiss.IndexFlatIP] = None   # Inner Product (cosine after L2 norm)
        self._chunks: list[Chunk] = []                    # parallel list to index rows
        self._loaded = False
        self.repository: dict[str, str] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def build(self, chunks: list[Chunk]) -> None:
        """Embed all chunks and build a fresh FAISS index."""
        import faiss
        if not chunks:
            raise ValueError("No code chunks were produced.")
        logger.info("Building vector store for %d chunks ...", len(chunks))
        texts = [c.text for c in chunks]
        embeddings = self._embed_texts(texts)

        # L2-normalise for cosine similarity via inner product
        norm_embs = self._normalise(embeddings)

        self._index = faiss.IndexFlatIP(norm_embs.shape[1])
        self._index.add(norm_embs)
        self._chunks = chunks
        self._loaded = True

        self._save()
        logger.info("Vector store built and saved (%d vectors).", len(chunks))

    def search(
        self,
        query: str,
        top_k: int = TOP_K,
        mmr_lambda: float = 0.6,
    ) -> list[tuple[Chunk, float]]:
        """
        Semantic search with Maximal Marginal Relevance for diversity.
        Returns list of (Chunk, similarity_score) sorted by relevance.
        """
        if not self._loaded:
            raise RuntimeError("Vector store not loaded. Call build() or load() first.")

        query_emb = self._embed_texts([query])
        query_norm = self._normalise(query_emb)  # shape (1, D)

        # Retrieve a larger candidate pool for MMR
        candidate_k = min(top_k * 4, len(self._chunks))
        scores_arr, indices_arr = self._index.search(query_norm, candidate_k)
        scores = scores_arr[0].tolist()
        indices = indices_arr[0].tolist()

        # Filter invalid indices
        candidates = [(i, s) for i, s in zip(indices, scores) if i >= 0]

        # MMR re-ranking
        selected = self._mmr(query_norm[0], candidates, top_k, mmr_lambda)

        return [(self._chunks[i], s) for i, s in selected]

    def load(self) -> bool:
        """Read the current atomic snapshot, with support for the original index files."""
        snapshot = VECTOR_STORE_PATH / "store.zip"
        legacy_index = VECTOR_STORE_PATH / "index.faiss"
        if not snapshot.exists() and not (legacy_index.exists() and METADATA_PATH.exists()):
            return False
        try:
            import faiss
            if snapshot.exists():
                with zipfile.ZipFile(snapshot) as archive:
                    metadata = json.loads(archive.read("metadata.json"))
                    if metadata["embedding_model"] != EMBEDDING_MODEL:
                        raise ValueError("Embedding model changed. Reindex the repository.")
                    index = faiss.deserialize_index(np.frombuffer(archive.read("index.faiss"), dtype=np.uint8))
                chunks = [Chunk.from_dict(item) for item in metadata["chunks"]]
                repository = metadata.get("repository", {})
            else:
                index = faiss.read_index(str(legacy_index))
                chunks = [Chunk.from_dict(item) for item in json.loads(METADATA_PATH.read_text(encoding="utf-8"))]
                repository = {}
            if index.ntotal != len(chunks) or not chunks:
                raise ValueError("Index and chunk metadata do not match.")
            self._index = index
            self._chunks = chunks
            self.repository = repository
            self._loaded = True
            logger.info("Loaded vector store with %d chunks.", len(chunks))
            return True
        except Exception:
            logger.exception("Could not restore vector store")
            self._index = None
            self._chunks = []
            self.repository = {}
            self._loaded = False
            return False

    def clear(self) -> None:
        """Remove persisted data before clearing the active in-memory index."""
        (VECTOR_STORE_PATH / "index.faiss").unlink(missing_ok=True)
        METADATA_PATH.unlink(missing_ok=True)
        (VECTOR_STORE_PATH / "store.zip").unlink(missing_ok=True)
        self._index = None
        self._chunks = []
        self._loaded = False
        self.repository = {}
        logger.info("Vector store cleared.")

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    @property
    def num_chunks(self) -> int:
        return len(self._chunks)

    @property
    def chunks(self) -> list[Chunk]:
        return self._chunks

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _get_model(self) -> SentenceTransformer:
        """Lazy-load the sentence-transformers model (downloads once, then cached)."""
        if self._model is None:
            logger.info("Loading embedding model '%s' (downloads once) ...", EMBEDDING_MODEL)
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(EMBEDDING_MODEL)
            logger.info("Embedding model loaded.")
        return self._model

    def _embed_texts(self, texts: list[str]) -> np.ndarray:
        """Embed texts locally using sentence-transformers. No API calls, no rate limits."""
        model = self._get_model()

        # Replace empty strings
        texts = [t if t.strip() else " " for t in texts]

        all_embeddings: list[np.ndarray] = []
        for batch_start in range(0, len(texts), _EMBED_BATCH_SIZE):
            batch = texts[batch_start : batch_start + _EMBED_BATCH_SIZE]
            # sentence-transformers returns a numpy array directly
            batch_embs = model.encode(
                batch,
                batch_size=_EMBED_BATCH_SIZE,
                show_progress_bar=False,
                convert_to_numpy=True,
                normalize_embeddings=False,  # we normalise ourselves
            )
            all_embeddings.append(batch_embs)

        return np.vstack(all_embeddings).astype(np.float32)

    @staticmethod
    def _normalise(arr: np.ndarray) -> np.ndarray:
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        return (arr / norms).astype(np.float32)

    def _mmr(
        self,
        query_vec: np.ndarray,           # shape (D,)
        candidates: list[tuple[int, float]],
        top_k: int,
        lambda_: float,
    ) -> list[tuple[int, float]]:
        """
        Maximal Marginal Relevance selection.
        lambda_ = 1.0 → pure relevance; 0.0 → pure diversity.
        """
        if not candidates:
            return []

        selected: list[tuple[int, float]] = []
        remaining = list(candidates)

        def get_vec(idx: int) -> np.ndarray:
            return self._index.reconstruct(idx)  # type: ignore[union-attr]

        while remaining and len(selected) < top_k:
            mmr_scores: list[tuple[int, float, float]] = []

            for idx, rel_score in remaining:
                if not selected:
                    mmr_score = rel_score
                else:
                    cand_vec = get_vec(idx)
                    sim_to_selected = max(
                        float(np.dot(cand_vec, get_vec(s_idx)))
                        for s_idx, _ in selected
                    )
                    mmr_score = lambda_ * rel_score - (1 - lambda_) * sim_to_selected

                mmr_scores.append((idx, rel_score, mmr_score))

            mmr_scores.sort(key=lambda x: x[2], reverse=True)
            best_idx, best_rel, _ = mmr_scores[0]
            selected.append((best_idx, best_rel))
            remaining = [(i, s) for i, s in remaining if i != best_idx]

        return selected

    def _save(self) -> None:
        """Replace index, chunks, and repository metadata as one snapshot."""
        import faiss
        metadata = {
            "embedding_model": EMBEDDING_MODEL,
            "repository": self.repository,
            "chunks": [chunk.to_dict() for chunk in self._chunks],
        }
        with tempfile.NamedTemporaryFile(dir=VECTOR_STORE_PATH, suffix=".tmp", delete=False) as temporary:
            temporary_path = Path(temporary.name)
        try:
            with zipfile.ZipFile(temporary_path, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("index.faiss", faiss.serialize_index(self._index).tobytes())
                archive.writestr("metadata.json", json.dumps(metadata, ensure_ascii=False))
            os.replace(temporary_path, VECTOR_STORE_PATH / "store.zip")
        finally:
            temporary_path.unlink(missing_ok=True)
