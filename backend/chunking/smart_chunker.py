"""
smart_chunker.py — Converts parsed CodeBlocks into indexable chunks with metadata.

Strategy:
  1. Each Tree-sitter block becomes its own chunk (function, class, method).
  2. If a block exceeds MAX_CHUNK_TOKENS, it is split by lines with overlap.
  3. Every chunk carries rich metadata for provenance tracking.
"""

from __future__ import annotations
import json
import logging
from dataclasses import dataclass, asdict
from typing import Any

from functools import lru_cache

from backend.config import MAX_CHUNK_TOKENS, CHUNK_OVERLAP_LINES
from backend.ingestion.parser import CodeBlock

logger = logging.getLogger(__name__)

# Tokenizer for token counting (cl100k_base used by gpt-4 and text-embedding-3-*)
@lru_cache(maxsize=1)
def get_tokenizer():
    import tiktoken
    return tiktoken.get_encoding("cl100k_base")


@dataclass
class Chunk:
    """A single indexable text chunk with full metadata."""
    chunk_id: str             # unique identifier (file::name::start)
    text: str                 # the actual text that gets embedded
    file_path: str
    language: str
    chunk_type: str           # function | class | method | module | fragment
    name: str
    start_line: int
    end_line: int
    num_tokens: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Chunk":
        return cls(**d)


def count_tokens(text: str) -> int:
    return len(get_tokenizer().encode(text, disallowed_special=()))


class SmartChunker:
    """
    Converts a list of CodeBlocks into Chunks that are ready for embedding.
    Ensures no chunk exceeds MAX_CHUNK_TOKENS; splits oversized blocks.
    """

    def __init__(
        self,
        max_tokens: int = MAX_CHUNK_TOKENS,
        overlap_lines: int = CHUNK_OVERLAP_LINES,
    ):
        self.max_tokens = max_tokens
        self.overlap_lines = overlap_lines

    def chunk_blocks(self, blocks: list[CodeBlock]) -> list[Chunk]:
        """Convert a list of CodeBlocks into Chunks."""
        chunks: list[Chunk] = []
        for block in blocks:
            chunks.extend(self._process_block(block))
        return chunks

    def _process_block(self, block: CodeBlock) -> list[Chunk]:
        """Process a single CodeBlock — split if too large."""
        # Prepend a context header so the embedding captures file/symbol context
        header = (
            f"# File: {block.file_path}\n"
            f"# Language: {block.language}\n"
            f"# Type: {block.chunk_type} | Name: {block.name}\n"
            f"# Lines: {block.start_line}–{block.end_line}\n\n"
        )
        full_text = header + block.source
        num_tokens = count_tokens(full_text)

        if num_tokens <= self.max_tokens:
            return [self._make_chunk(block, block.source, block.start_line, block.end_line, 0)]

        # Split the block by lines
        return self._split_block(block, header)

    def _split_block(self, block: CodeBlock, header: str) -> list[Chunk]:
        """Split an oversized block into overlapping line-based sub-chunks."""
        lines = block.source.splitlines()
        chunks: list[Chunk] = []
        idx = 0
        fragment_num = 0

        while idx < len(lines):
            fragment_lines = []
            token_count = count_tokens(header)

            j = idx
            while j < len(lines):
                candidate = lines[j]
                token_count += count_tokens(candidate + "\n")
                if token_count > self.max_tokens and fragment_lines:
                    break
                fragment_lines.append(candidate)
                j += 1

            if not fragment_lines:
                # Single line is too long — take it anyway
                fragment_lines = [lines[idx]]
                j = idx + 1

            fragment_source = "\n".join(fragment_lines)
            abs_start = block.start_line + idx
            abs_end   = block.start_line + j - 1

            chunks.append(
                self._make_chunk(
                    block, fragment_source, abs_start, abs_end, fragment_num
                )
            )
            fragment_num += 1

            # Move forward with overlap
            idx = max(idx + 1, j - self.overlap_lines)

        return chunks

    def _make_chunk(
        self,
        block: CodeBlock,
        source: str,
        start_line: int,
        end_line: int,
        fragment_num: int,
    ) -> Chunk:
        header = (
            f"# File: {block.file_path}\n"
            f"# Language: {block.language}\n"
            f"# Type: {block.chunk_type} | Name: {block.name}"
            + (f" [part {fragment_num + 1}]" if fragment_num > 0 else "")
            + f"\n# Lines: {start_line}–{end_line}\n\n"
        )
        text = header + source
        chunk_id = f"{block.file_path}::{block.name}::{start_line}"

        return Chunk(
            chunk_id=chunk_id,
            text=text,
            file_path=block.file_path,
            language=block.language,
            chunk_type=block.chunk_type if fragment_num == 0 else "fragment",
            name=block.name,
            start_line=start_line,
            end_line=end_line,
            num_tokens=count_tokens(text),
        )
