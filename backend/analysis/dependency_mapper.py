"""
dependency_mapper.py — Build an import/dependency graph for the indexed codebase.

Uses regex-based import extraction (faster, no AST needed for cross-file analysis).
Tracks both internal (project) and external (library) dependencies.
"""

from __future__ import annotations
import re
import logging
from pathlib import Path
from collections import defaultdict

from backend.chunking.smart_chunker import Chunk

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Import extraction regexes per language
# ---------------------------------------------------------------------------

_IMPORT_PATTERNS: dict[str, list[tuple[str, int]]] = {
    "python": [
        # from module import name
        (r"^from\s+([\w.]+)\s+import", 1),
        # import module
        (r"^import\s+([\w.,\s]+)", 1),
    ],
    "javascript": [
        # import ... from 'module'
        (r"""(?:import|require)\s*(?:\(?\s*['"])([^'"]+)['"]""", 1),
    ],
    "typescript": [
        (r"""(?:import|require)\s*(?:\(?\s*['"])([^'"]+)['"]""", 1),
    ],
    "java": [
        (r"^import\s+([\w.]+);", 1),
    ],
    "go": [
        (r'"([\w./\-]+)"', 1),
    ],
    "rust": [
        (r"^use\s+([\w:]+)", 1),
        (r"^extern crate\s+(\w+)", 1),
    ],
    "cpp": [
        (r'^#include\s+[<"]([\w./]+)[>"]', 1),
    ],
    "c": [
        (r'^#include\s+[<"]([\w./]+)[>"]', 1),
    ],
    "c_sharp": [
        (r"^using\s+([\w.]+);", 1),
    ],
    "ruby": [
        (r"""^require(?:_relative)?\s+['"]([^'"]+)['"]""", 1),
    ],
    "php": [
        (r"""(?:require|include)(?:_once)?\s+['"]([^'"]+)['"]""", 1),
    ],
    "kotlin": [
        (r"^import\s+([\w.]+)", 1),
    ],
}


class DependencyMapper:
    """Builds a dependency graph from import statements in indexed chunks."""

    def __init__(self, chunks: list[Chunk]) -> None:
        self._chunks = chunks
        self._file_chunks: dict[str, list[Chunk]] = defaultdict(list)
        for c in chunks:
            self._file_chunks[c.file_path].append(c)

    def build_graph(self) -> dict:
        """
        Returns:
          {
            "nodes": [...file paths...],
            "edges": [{"source": fp, "target": dep, "import_name": dep}, ...],
          }
        """
        nodes = list(self._file_chunks.keys())
        edges: list[dict] = []

        # Build a lookup of relative paths for resolving internal imports
        file_stems: dict[str, str] = {
            Path(fp).stem: fp for fp in nodes
        }
        file_names: dict[str, str] = {
            Path(fp).name: fp for fp in nodes
        }

        for file_path, file_chunks in self._file_chunks.items():
            language = file_chunks[0].language if file_chunks else "unknown"
            patterns = _IMPORT_PATTERNS.get(language, [])

            # Aggregate all source lines for this file
            all_lines: list[str] = []
            for c in sorted(file_chunks, key=lambda x: x.start_line):
                src = c.text.split("\n\n", 1)[-1] if "\n\n" in c.text else c.text
                all_lines.extend(src.splitlines())

            seen: set[str] = set()
            for line in all_lines:
                line = line.strip()
                for pattern, group_idx in patterns:
                    m = re.search(pattern, line, re.MULTILINE)
                    if m:
                        raw = m.group(group_idx).strip().rstrip(";").strip()
                        # Handle comma-separated Python imports: import os, sys
                        for dep in re.split(r",\s*", raw):
                            dep = dep.strip().split(" as ")[0].strip()
                            if not dep or dep in seen:
                                continue
                            seen.add(dep)

                            # Try to resolve to an internal file
                            resolved = self._resolve(dep, file_stems, file_names, file_path)
                            edges.append({
                                "source": file_path,
                                "target": resolved or dep,
                                "import_name": dep,
                            })

        return {"nodes": nodes, "edges": edges}

    # ------------------------------------------------------------------

    def _resolve(
        self,
        dep: str,
        file_stems: dict[str, str],
        file_names: dict[str, str],
        current_file: str,
    ) -> str | None:
        """Try to resolve an import string to a known internal file path."""
        # Direct stem match: auth → auth.py
        last_part = dep.split(".")[-1].split("/")[-1]
        if last_part in file_stems:
            return file_stems[last_part]
        # Relative path reference: ./utils → utils.py
        stem = Path(dep).stem
        if stem in file_stems:
            return file_stems[stem]
        return None
