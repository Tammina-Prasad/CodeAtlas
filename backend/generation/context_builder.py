"""
context_builder.py — Assembles retrieved code chunks into a token-safe LLM context.

Ensures we never exceed MAX_CONTEXT_TOKENS by greedily adding chunks until full.
"""

from __future__ import annotations
import logging


from backend.config import MAX_CONTEXT_TOKENS
from backend.chunking.smart_chunker import Chunk, count_tokens

logger = logging.getLogger(__name__)



class ContextBuilder:
    """Assembles retrieved chunks into a coherent, token-bounded context string."""

    def __init__(self, max_tokens: int = MAX_CONTEXT_TOKENS) -> None:
        self.max_tokens = max_tokens

    def build(
        self,
        results: list[tuple[Chunk, float]],
        query: str,
    ) -> tuple[str, list[Chunk]]:
        """
        Greedily add chunks until the token budget is exhausted.
        Returns (context_string, included_chunks).
        """
        # Reserve tokens for system prompt and query
        reserved = count_tokens(query) + 500
        budget = self.max_tokens - reserved

        sections: list[str] = []
        included: list[Chunk] = []
        used_tokens = 0

        for chunk, score in results:
            section = self._format_chunk(chunk, score)
            section_tokens = count_tokens(section)

            if used_tokens + section_tokens > budget:
                logger.debug(
                    "Context budget exhausted at %d tokens (skipping %s)",
                    used_tokens,
                    chunk.chunk_id,
                )
                continue

            sections.append(section)
            included.append(chunk)
            used_tokens += section_tokens

        context = (
            "Below are the relevant code snippets retrieved from the codebase.\n"
            "Use ONLY this information to answer the user's question.\n\n"
            + "\n\n---\n\n".join(sections)
        )
        return context, included

    @staticmethod
    def _format_chunk(chunk: Chunk, score: float) -> str:
        return (
            f"📄 **File:** `{chunk.file_path}` | "
            f"**{chunk.chunk_type.capitalize()}:** `{chunk.name}` | "
            f"**Lines:** {chunk.start_line}–{chunk.end_line} | "
            f"**Relevance:** {score:.0%}\n\n"
            f"```{chunk.language}\n{chunk.text.split(chr(10)*2, 1)[-1].strip()}\n```"
        )
