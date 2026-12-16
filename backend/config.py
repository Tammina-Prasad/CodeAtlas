"""
config.py — Central configuration and environment settings.
All constants, model names, paths, and tuneable parameters live here.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Load .env from project root
# ---------------------------------------------------------------------------
load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")

# ---------------------------------------------------------------------------
# Groq (LLM) — Free tier at https://console.groq.com/
# ---------------------------------------------------------------------------
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
CHAT_MODEL: str = os.getenv("CHAT_MODEL", "llama-3.3-70b-versatile")

# ---------------------------------------------------------------------------
# Embeddings — sentence-transformers (local, 100% free)
# ---------------------------------------------------------------------------
EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
EMBEDDING_DIMENSION: int = 384  # all-MiniLM-L6-v2 output size

# ---------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------
TOP_K: int = int(os.getenv("TOP_K", "8"))          # chunks to retrieve
MMR_LAMBDA: float = float(os.getenv("MMR_LAMBDA", "0.6"))  # diversity vs relevance
MAX_CONTEXT_TOKENS: int = int(os.getenv("MAX_CONTEXT_TOKENS", "12000"))

# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------
MAX_CHUNK_TOKENS: int = int(os.getenv("MAX_CHUNK_TOKENS", "512"))
CHUNK_OVERLAP_LINES: int = int(os.getenv("CHUNK_OVERLAP_LINES", "5"))

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT: Path = Path(__file__).parent.parent
DATA_DIR: Path = PROJECT_ROOT / "data"
VECTOR_STORE_PATH: Path = DATA_DIR / "faiss_index"
REPO_CACHE_DIR: Path = DATA_DIR / "repos"
METADATA_PATH: Path = DATA_DIR / "chunks_metadata.json"

# Create dirs if needed
for _d in [DATA_DIR, VECTOR_STORE_PATH, REPO_CACHE_DIR]:
    _d.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Supported file extensions → Tree-sitter language names
# ---------------------------------------------------------------------------
SUPPORTED_EXTENSIONS: dict[str, str] = {
    ".py":   "python",
    ".js":   "javascript",
    ".ts":   "typescript",
    ".tsx":  "typescript",
    ".jsx":  "javascript",
    ".java": "java",
    ".go":   "go",
    ".rs":   "rust",
    ".cpp":  "cpp",
    ".cc":   "cpp",
    ".c":    "c",
    ".cs":   "c_sharp",
    ".rb":   "ruby",
    ".php":  "php",
    ".kt":   "kotlin",
    ".swift":"swift",
}

# Directories to always skip
IGNORED_DIRS: set[str] = {
    "node_modules", ".git", "dist", "build", "__pycache__",
    ".venv", "venv", "env", ".mypy_cache", ".pytest_cache",
    "target", "vendor", ".next", "out", "coverage",
}

# ---------------------------------------------------------------------------
# LLM prompts
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """You are an expert code analyst AI assistant. You answer questions \
about codebases STRICTLY based on the provided code snippets. \
Never invent code or logic that isn't shown in the context.

When answering:
1. Be precise and technical.
2. Always cite the file name and line numbers for every claim.
3. If the context doesn't contain enough information, say so explicitly.
4. Format code with markdown code blocks specifying the language.
5. Structure your answer with clear sections when appropriate.
6. Keep responses concise — Groq models have fast inference, use it well.
"""

QUERY_CLASSIFIER_PROMPT = """Classify the following user question about a codebase into EXACTLY one category:

Categories:
- explanation   : asking what code does, how something works
- bug           : looking for errors, issues, or unexpected behavior
- architecture  : asking about structure, design, or relationships between files/modules
- refactor      : asking for improvements or better ways to write code
- general       : any other question

Question: {query}

Reply with ONLY the category word, nothing else."""

QUERY_REWRITER_PROMPT = """You are a search query optimizer for a code retrieval system.
Rewrite the following user question to maximize retrieval effectiveness.
Make it more specific, technical, and include relevant programming terms.
Keep it concise (under 30 words).

Original question: {query}
Intent category: {intent}

Rewritten query:"""
