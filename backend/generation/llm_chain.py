"""
llm_chain.py â€” Groq-powered RAG chain with conversation memory.

Uses Groq's OpenAI-compatible API (free tier) with llama-3.3-70b-versatile.
"""

from __future__ import annotations
import logging
from collections import deque
from typing import Optional

from groq import Groq

from backend.config import GROQ_API_KEY, CHAT_MODEL, SYSTEM_PROMPT
from backend.chunking.smart_chunker import Chunk
from backend.generation.context_builder import ContextBuilder, count_tokens

logger = logging.getLogger(__name__)

# Number of recent turns to keep in memory
_MEMORY_WINDOW = 6


class LLMChain:
    """
    Manages the RAG conversation chain using Groq.

    State per session_id:
      - Rolling conversation history (last N turns)

    Each call produces a grounded answer that cites the provided chunks.
    """

    def __init__(self) -> None:
        self._client = Groq(api_key=GROQ_API_KEY, timeout=60, max_retries=1) if GROQ_API_KEY else None
        self._context_builder = ContextBuilder()
        # session_id â†’ deque of {"role": ..., "content": ...}
        self._sessions: dict[str, deque] = {}

    # ------------------------------------------------------------------

    def generate(
        self,
        query: str,
        results: list[tuple[Chunk, float]],
        intent: str,
        session_id: str = "default",
        external_history: Optional[list[dict]] = None,
    ) -> tuple[str, list[Chunk], int]:
        """
        Generate a Groq LLM response grounded in the retrieved chunks.
        Returns (answer_text, included_chunks, tokens_used).
        """
        # Build code context
        context, included_chunks = self._context_builder.build(results, query)

        # Assemble messages
        messages = self._build_messages(
            query=query,
            context=context,
            intent=intent,
            session_id=session_id,
            external_history=external_history or [],
        )

        # Call Groq
        try:
            response = self._client.chat.completions.create(
                model=CHAT_MODEL,
                messages=messages,
                temperature=0.2,
                max_tokens=2048,
            )
        except Exception as e:
            logger.error("Groq LLM call failed: %s", e)
            raise

        answer = response.choices[0].message.content or ""
        tokens_used = response.usage.total_tokens if response.usage else 0

        # Update session memory
        self._update_memory(session_id, query, answer)

        return answer, included_chunks, tokens_used

    def clear_session(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def clear_all(self) -> None:
        self._sessions.clear()

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------

    def _get_history(self, session_id: str) -> list[dict]:
        return list(self._sessions.get(session_id, []))

    def _update_memory(self, session_id: str, query: str, answer: str) -> None:
        if session_id not in self._sessions:
            self._sessions[session_id] = deque(maxlen=_MEMORY_WINDOW * 2)
        mem = self._sessions[session_id]
        mem.append({"role": "user", "content": query})
        mem.append({"role": "assistant", "content": answer})

    def _build_messages(
        self,
        query: str,
        context: str,
        intent: str,
        session_id: str,
        external_history: list[dict],
    ) -> list[dict]:
        """Build the complete message list for the Groq API call."""
        system = SYSTEM_PROMPT + f"\n\nDetected query intent: **{intent}**"

        messages = [{"role": "system", "content": system}]

        # Add prior conversation history (from client or in-memory)
        history = external_history or self._get_history(session_id)
        for msg in history[-_MEMORY_WINDOW * 2 :]:
            messages.append(msg)

        # Final user message combines the query with the retrieved context
        user_content = (
            f"**User Question:** {query}\n\n"
            f"**Retrieved Code Context:**\n\n{context}\n\n"
            "Please answer the question based ONLY on the code above. "
            "Cite exact file paths and line numbers for every claim."
        )
        messages.append({"role": "user", "content": user_content})

        return messages
