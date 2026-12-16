"""
summarizer.py â€” Generate file-level and repo-level summaries using Groq.

Summaries are cached in memory to avoid redundant API calls during a session.
"""

from __future__ import annotations
import logging
from pathlib import Path

from groq import Groq

from backend.config import GROQ_API_KEY, CHAT_MODEL, MAX_CHUNK_TOKENS
from backend.chunking.smart_chunker import Chunk, count_tokens

logger = logging.getLogger(__name__)

_FILE_SUMMARY_PROMPT = """You are a code analyst. Summarize the following source file in 3-5 sentences.
Focus on: what the file does, its key functions/classes, and its role in the codebase.
Be concise and technical.

File: {file_path}
Language: {language}

Code:
{code}

Summary:"""

_REPO_SUMMARY_PROMPT = """You are a senior software architect. Given these file summaries, write a 
comprehensive overview of this codebase in 4-6 sentences.
Cover: main purpose, architecture pattern, key components, and technology stack.

File summaries:
{summaries}

Repository overview:"""


class Summarizer:
    """Generates Groq-powered summaries of files and the whole repo."""

    def __init__(self, chunks: list[Chunk]) -> None:
        self._client = Groq(api_key=GROQ_API_KEY, timeout=60, max_retries=1) if GROQ_API_KEY else None
        self._chunks = chunks
        self._file_summary_cache: dict[str, str] = {}
        self._repo_summary_cache: str = ""

        # Build file â†’ chunks map
        self._file_chunks: dict[str, list[Chunk]] = {}
        for c in chunks:
            self._file_chunks.setdefault(c.file_path, []).append(c)

    # ------------------------------------------------------------------

    def summarize_file(self, file_path: str) -> dict:
        """Return a summary dict for one file."""
        if file_path not in self._file_chunks:
            return {"error": f"File not found in index: {file_path}"}

        chunks = self._file_chunks[file_path]
        language = chunks[0].language if chunks else "unknown"

        # Collect code up to token limit
        code_parts = []
        token_budget = 3000
        for c in sorted(chunks, key=lambda x: x.start_line):
            snippet = c.text
            if count_tokens(snippet) + sum(count_tokens(p) for p in code_parts) < token_budget:
                code_parts.append(snippet)
            else:
                break
        code = "\n\n".join(code_parts)

        # Extract functions and classes from chunk metadata
        functions = [c.name for c in chunks if c.chunk_type == "function"]
        classes   = [c.name for c in chunks if c.chunk_type == "class"]
        num_lines = max((c.end_line for c in chunks), default=0)

        summary = self._file_summary_cache.get(file_path)
        if not summary:
            summary = self._call_llm(
                _FILE_SUMMARY_PROMPT.format(
                    file_path=file_path,
                    language=language,
                    code=code[:8000],
                )
            )
            self._file_summary_cache[file_path] = summary

        return {
            "file_path": file_path,
            "language": language,
            "summary": summary,
            "functions": list(dict.fromkeys(functions)),
            "classes":   list(dict.fromkeys(classes)),
            "num_lines": num_lines,
        }

    def summarize_repo(self, repo_name: str) -> str:
        """Return an overall repo summary."""
        if self._repo_summary_cache:
            return self._repo_summary_cache

        file_paths = list(self._file_chunks.keys())[:30]
        summaries_parts: list[str] = []
        for fp in file_paths:
            info = self.summarize_file(fp)
            if "summary" in info:
                summaries_parts.append(f"- **{Path(fp).name}**: {info['summary']}")

        if not summaries_parts:
            return "No files were indexed."

        combined = "\n".join(summaries_parts)
        summary = self._call_llm(
            _REPO_SUMMARY_PROMPT.format(summaries=combined[:6000])
        )
        self._repo_summary_cache = summary
        return summary

    # ------------------------------------------------------------------

    def _call_llm(self, prompt: str) -> str:
        try:
            resp = self._client.chat.completions.create(
                model=CHAT_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=400,
            )
            return resp.choices[0].message.content.strip()
        except Exception:
            logger.exception("Groq summarizer call failed")
            raise
