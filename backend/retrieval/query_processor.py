"""
query_processor.py â€” Intent classification and query rewriting using Groq.

Two-stage transformation:
  1. Classify intent (explanation / bug / architecture / refactor / general)
  2. Rewrite query to include technical terms that improve retrieval
"""

from __future__ import annotations
import logging
from typing import Tuple

from groq import Groq

from backend.config import GROQ_API_KEY, CHAT_MODEL, QUERY_CLASSIFIER_PROMPT, QUERY_REWRITER_PROMPT

logger = logging.getLogger(__name__)


VALID_INTENTS = {"explanation", "bug", "architecture", "refactor", "general"}


class QueryProcessor:
    """Classifies and rewrites user queries using Groq for improved RAG retrieval."""

    def __init__(self) -> None:
        self._client = Groq(api_key=GROQ_API_KEY, timeout=60, max_retries=1) if GROQ_API_KEY else None

    def process(self, query: str) -> Tuple[str, str]:
        """
        Returns (intent, rewritten_query).
        Falls back gracefully if the Groq call fails.
        """
        if self._client is None:
            return "general", query
        intent = self._classify(query)
        rewritten = self._rewrite(query, intent)
        logger.debug("Query intent=%s | rewritten='%s'", intent, rewritten)
        return intent, rewritten

    # ------------------------------------------------------------------

    def _classify(self, query: str) -> str:
        try:
            prompt = QUERY_CLASSIFIER_PROMPT.format(query=query)
            resp = self._client.chat.completions.create(
                model=CHAT_MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=10,
                temperature=0.0,
            )
            result = resp.choices[0].message.content.strip().lower()
            for intent in VALID_INTENTS:
                if intent in result:
                    return intent
            return "general"
        except Exception as e:
            logger.warning("Intent classification failed: %s", e)
            return "general"

    def _rewrite(self, query: str, intent: str) -> str:
        try:
            prompt = QUERY_REWRITER_PROMPT.format(query=query, intent=intent)
            resp = self._client.chat.completions.create(
                model=CHAT_MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=80,
                temperature=0.3,
            )
            rewritten = resp.choices[0].message.content.strip()
            if rewritten and len(rewritten) < 300:
                return rewritten
            return query
        except Exception as e:
            logger.warning("Query rewriting failed: %s", e)
            return query
