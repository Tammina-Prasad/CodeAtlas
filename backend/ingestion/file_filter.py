"""
file_filter.py — Walk a repository directory and return relevant source files.
Respects extension whitelist and ignores build/cache directories.
"""

from __future__ import annotations
import os
from pathlib import Path
from typing import Iterator

from backend.config import SUPPORTED_EXTENSIONS, IGNORED_DIRS


class FileFilter:
    """Yields all source-code files worth indexing inside a repo directory."""

    def __init__(
        self,
        max_file_size_kb: int = 500,   # skip huge generated files
    ):
        self.max_bytes = max_file_size_kb * 1024

    def iter_files(self, repo_path: Path) -> Iterator[Path]:
        """
        Recursively walk repo_path, yielding Path objects for every
        supported source file that passes all filters.
        """
        repo_path = repo_path.resolve()
        for root, dirs, files in os.walk(repo_path):
            # Prune ignored directories in-place (affects os.walk)
            dirs[:] = [
                d for d in dirs
                if d not in IGNORED_DIRS and not d.startswith(".")
            ]

            root_path = Path(root)

            for fname in files:
                fpath = root_path / fname

                if fpath.is_symlink():
                    continue

                # Extension check
                if fpath.suffix.lower() not in SUPPORTED_EXTENSIONS:
                    continue

                # Size guard
                try:
                    if fpath.stat().st_size > self.max_bytes:
                        continue
                except OSError:
                    continue

                yield fpath

    def get_language(self, file_path: Path) -> str:
        """Return the language name for a given file path."""
        return SUPPORTED_EXTENSIONS.get(file_path.suffix.lower(), "unknown")

    def collect(self, repo_path: Path) -> list[Path]:
        """Convenience method — return a sorted list of all matching files."""
        return sorted(self.iter_files(repo_path))
