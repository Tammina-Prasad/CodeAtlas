"""
parser.py — Tree-sitter based code parser.

Extracts top-level and nested functions, classes, and methods from source files
with their precise line ranges. Falls back to whole-file blocks when a language
grammar isn't available.
"""

from __future__ import annotations
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from backend.config import SUPPORTED_EXTENSIONS

logger = logging.getLogger(__name__)


@dataclass
class CodeBlock:
    """Represents a parsed structural block (function, class, method, module)."""
    file_path: str
    language: str
    chunk_type: str          # function | class | method | module
    name: str
    start_line: int          # 1-indexed
    end_line: int            # 1-indexed, inclusive
    source: str              # raw source text of the block


# ---------------------------------------------------------------------------
# Tree-sitter query strings by language
# Captures functions, classes, and methods
# ---------------------------------------------------------------------------

_QUERIES: dict[str, str] = {
    "python": """
        (function_definition name: (identifier) @name) @block
        (class_definition name: (identifier) @name) @block
    """,
    "javascript": """
        (function_declaration name: (identifier) @name) @block
        (class_declaration name: (identifier) @name) @block
        (method_definition name: (property_identifier) @name) @block
        (arrow_function) @block
    """,
    "typescript": """
        (function_declaration name: (identifier) @name) @block
        (class_declaration name: (identifier) @name) @block
        (method_definition name: (property_identifier) @name) @block
    """,
    "java": """
        (method_declaration name: (identifier) @name) @block
        (class_declaration name: (identifier) @name) @block
        (constructor_declaration name: (identifier) @name) @block
    """,
    "go": """
        (function_declaration name: (identifier) @name) @block
        (method_declaration name: (field_identifier) @name) @block
        (type_declaration (type_spec name: (type_identifier) @name)) @block
    """,
    "rust": """
        (function_item name: (identifier) @name) @block
        (struct_item name: (type_identifier) @name) @block
        (impl_item type: (type_identifier) @name) @block
    """,
    "cpp": """
        (function_definition declarator: (function_declarator
            declarator: (identifier) @name)) @block
        (class_specifier name: (type_identifier) @name) @block
    """,
    "c": """
        (function_definition declarator: (function_declarator
            declarator: (identifier) @name)) @block
    """,
    "c_sharp": """
        (method_declaration name: (identifier) @name) @block
        (class_declaration name: (identifier) @name) @block
        (constructor_declaration name: (identifier) @name) @block
    """,
    "ruby": """
        (method name: (identifier) @name) @block
        (class name: (constant) @name) @block
        (module name: (constant) @name) @block
    """,
}


class CodeParser:
    """
    Parses source files using Tree-sitter grammars.
    Gracefully degrades to full-file blocks when grammars aren't available.
    """

    def __init__(self) -> None:
        self._parsers: dict[str, object] = {}
        self._tree_sitter_available = self._check_tree_sitter()

    # ------------------------------------------------------------------

    def _check_tree_sitter(self) -> bool:
        try:
            import tree_sitter_languages  # noqa: F401
            return True
        except ImportError:
            try:
                import tree_sitter  # noqa: F401
                return True
            except ImportError:
                logger.warning(
                    "tree-sitter not installed. Falling back to line-based parsing."
                )
                return False

    def _get_parser(self, language: str):
        """Lazy-load and cache a Tree-sitter parser for a given language."""
        if language in self._parsers:
            return self._parsers[language]

        try:
            from tree_sitter import Parser
            from tree_sitter_language_pack import get_language
            grammar_name = {"c_sharp": "csharp"}.get(language, language)
            ts_lang = get_language(grammar_name)
            parser = Parser(ts_lang)
            self._parsers[language] = (parser, ts_lang)
            return self._parsers[language]
        except ImportError:
            pass
        except Exception as error:
            logger.debug("Could not load language pack grammar for %s: %s", language, error)

        try:
            # tree-sitter-languages 1.10.x (uses tree-sitter 0.21.x API)
            from tree_sitter_languages import get_language, get_parser  # type: ignore
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                parser = get_parser(language)
                ts_lang = get_language(language)
            self._parsers[language] = (parser, ts_lang)
            return self._parsers[language]
        except Exception:
            pass

        try:
            # Fallback: individual tree-sitter-{lang} packages (tree-sitter 0.22+)
            import tree_sitter  # type: ignore
            lang_module_name = f"tree_sitter_{language.replace('-', '_')}"
            import importlib
            lang_mod = importlib.import_module(lang_module_name)
            ts_lang = tree_sitter.Language(lang_mod.language())
            parser = tree_sitter.Parser(ts_lang)
            self._parsers[language] = (parser, ts_lang)
            return self._parsers[language]
        except Exception as e:
            logger.debug("Could not load Tree-sitter grammar for %s: %s", language, e)
            self._parsers[language] = None
            return None

    # ------------------------------------------------------------------

    def parse_file(self, file_path: Path, language: str) -> list[CodeBlock]:
        """
        Parse a source file and return a list of CodeBlocks.
        Uses Tree-sitter when available; falls back to whole-file block.
        """
        try:
            source = file_path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            logger.warning("Cannot read %s: %s", file_path, e)
            return []

        if not source.strip():
            return []

        if self._tree_sitter_available:
            blocks = self._parse_with_tree_sitter(file_path, source, language)
            if blocks:
                return blocks

        # Fallback: treat entire file as one module block
        lines = source.splitlines()
        return [
            CodeBlock(
                file_path=str(file_path),
                language=language,
                chunk_type="module",
                name=file_path.stem,
                start_line=1,
                end_line=len(lines),
                source=source,
            )
        ]

    def _parse_with_tree_sitter(
        self, file_path: Path, source: str, language: str
    ) -> list[CodeBlock]:
        """Use Tree-sitter queries to extract structural blocks."""
        parser_data = self._get_parser(language)
        if parser_data is None:
            return []

        parser, ts_lang = parser_data
        source_bytes = source.encode("utf-8")

        try:
            tree = parser.parse(source_bytes)
        except Exception as e:
            logger.warning("Tree-sitter parse error in %s: %s", file_path, e)
            return []

        query_str = _QUERIES.get(language, "")
        if not query_str:
            return []

        try:
            if hasattr(ts_lang, "query"):
                query = ts_lang.query(query_str)
                if hasattr(query, "captures"):
                    captures = query.captures(tree.root_node)
                else:
                    from tree_sitter import QueryCursor
                    captures = QueryCursor(query).captures(tree.root_node)
            else:
                from tree_sitter import Query, QueryCursor
                query = Query(ts_lang, query_str)
                captures = QueryCursor(query).captures(tree.root_node)
        except Exception as e:
            logger.debug("Query error for %s: %s", language, e)
            return []

        lines = source.splitlines()
        blocks: list[CodeBlock] = []
        seen_ranges: set[tuple[int, int]] = set()

        # captures is a dict: {capture_name: [nodes]} or list of (node, capture_name)
        if isinstance(captures, dict):
            block_nodes = captures.get("block", [])
            name_nodes  = captures.get("name", [])
        else:
            # list of (node, name) tuples
            block_nodes = [n for n, c in captures if c == "block"]
            name_nodes  = [n for n, c in captures if c == "name"]

        # Build name map: start_byte → name_text
        name_map: dict[int, str] = {}
        for nn in name_nodes:
            name_map[nn.start_byte] = nn.text.decode("utf-8", errors="replace")

        for node in block_nodes:
            start = node.start_point[0] + 1  # 0-indexed → 1-indexed
            end   = node.end_point[0] + 1

            if (start, end) in seen_ranges:
                continue
            seen_ranges.add((start, end))

            # Determine block type
            chunk_type = self._node_type(node.type)

            # Find name: look for child name node
            name = self._extract_name(node, name_nodes, source_bytes) or file_path.stem

            block_source = "\n".join(lines[start - 1 : end])

            blocks.append(
                CodeBlock(
                    file_path=str(file_path),
                    language=language,
                    chunk_type=chunk_type,
                    name=name,
                    start_line=start,
                    end_line=end,
                    source=block_source,
                )
            )

        return blocks

    def _extract_name(self, block_node, name_nodes: list, source_bytes: bytes) -> Optional[str]:
        """Find the name node that belongs to this block node."""
        block_start = block_node.start_byte
        block_end   = block_node.end_byte
        for nn in name_nodes:
            if block_start <= nn.start_byte <= block_end:
                return nn.text.decode("utf-8", errors="replace")
        return None

    @staticmethod
    def _node_type(ts_type: str) -> str:
        if "class" in ts_type:
            return "class"
        if "method" in ts_type:
            return "method"
        if "function" in ts_type or "arrow" in ts_type:
            return "function"
        if "struct" in ts_type or "impl" in ts_type:
            return "struct"
        return "block"
