"""
bug_detector.py — Static pattern-based bug and code smell detection.

Scans indexed chunks for common anti-patterns without running the code.
Returns structured issue reports with file + line references.
"""

from __future__ import annotations
import re
import logging
from dataclasses import dataclass
from typing import Callable

from backend.chunking.smart_chunker import Chunk

logger = logging.getLogger(__name__)


@dataclass
class Issue:
    severity: str        # error | warning | info
    category: str
    file: str
    line: int
    description: str
    suggestion: str


# ---------------------------------------------------------------------------
# Pattern rules: (category, severity, regex_pattern, description, suggestion)
# Each pattern is checked line-by-line
# ---------------------------------------------------------------------------

_LINE_PATTERNS: list[tuple[str, str, str, str, str]] = [
    # Python
    (
        "broad_exception",
        "warning",
        r"^\s*except\s*:",
        "Bare `except:` catches all exceptions including SystemExit and KeyboardInterrupt.",
        "Catch specific exceptions: `except ValueError:` or `except (TypeError, ValueError):`."
    ),
    (
        "broad_exception",
        "warning",
        r"^\s*except\s+Exception\s*:",
        "`except Exception` is overly broad — may hide real errors.",
        "Catch specific exceptions where possible."
    ),
    (
        "print_debug",
        "info",
        r"^\s*print\s*\(",
        "Debug `print()` statement found.",
        "Replace with `logging.debug()` or `logging.info()` for production code."
    ),
    (
        "magic_number",
        "info",
        r"(?<!['\"\w])\b([2-9]\d{2,}|[1-9]\d{3,})\b(?!['\"])",
        "Magic number detected (large literal).",
        "Extract to a named constant for readability."
    ),
    (
        "hardcoded_secret",
        "error",
        r"(?i)(password|secret|api_key|token)\s*=\s*['\"][^'\"]{6,}['\"]",
        "Possible hardcoded credential or secret.",
        "Move secrets to environment variables or a secrets manager."
    ),
    (
        "mutable_default_arg",
        "warning",
        r"def\s+\w+\s*\(.*=\s*(\[\]|\{\}|\(\))",
        "Mutable default argument (list/dict/set) in function signature.",
        "Use `None` as default and initialize inside the function."
    ),
    (
        "todo_fixme",
        "info",
        r"#\s*(TODO|FIXME|HACK|XXX|BUG)\b",
        "Unresolved TODO/FIXME comment.",
        "Track this as a proper issue or resolve before production."
    ),
    # JavaScript / TypeScript
    (
        "eval_usage",
        "error",
        r"\beval\s*\(",
        "`eval()` is a security risk and performance anti-pattern.",
        "Avoid `eval()`; use safer alternatives like `JSON.parse()` or a template engine."
    ),
    (
        "console_log",
        "info",
        r"\bconsole\.(log|warn|error)\s*\(",
        "Debug console statement found.",
        "Remove or replace with a structured logger before production."
    ),
    (
        "var_usage",
        "info",
        r"^\s*var\s+",
        "`var` has function scope and can cause hoisting bugs.",
        "Use `const` or `let` instead."
    ),
    # General
    (
        "long_line",
        "info",
        r".{201,}",
        "Line exceeds 200 characters.",
        "Break into multiple lines for readability."
    ),
]


class BugDetector:
    """Static code analysis using regex patterns across indexed chunks."""

    def __init__(self, chunks: list[Chunk]) -> None:
        self._chunks = chunks

    def detect(self) -> list[Issue]:
        """Run all patterns across all chunks, return found issues."""
        issues: list[Issue] = []

        for chunk in self._chunks:
            # Only scan source (skip the header we prepend)
            source = chunk.text.split("\n\n", 1)[-1] if "\n\n" in chunk.text else chunk.text
            lines = source.splitlines()

            for line_offset, line in enumerate(lines):
                abs_line = chunk.start_line + line_offset

                for category, severity, pattern, desc, suggestion in _LINE_PATTERNS:
                    if re.search(pattern, line):
                        # Avoid duplicate issues at same file+line+category
                        dup = any(
                            i.file == chunk.file_path
                            and i.line == abs_line
                            and i.category == category
                            for i in issues
                        )
                        if not dup:
                            issues.append(
                                Issue(
                                    severity=severity,
                                    category=category,
                                    file=chunk.file_path,
                                    line=abs_line,
                                    description=desc,
                                    suggestion=suggestion,
                                )
                            )

        # Sort by severity then file then line
        severity_order = {"error": 0, "warning": 1, "info": 2}
        issues.sort(key=lambda i: (severity_order.get(i.severity, 3), i.file, i.line))
        return issues
