"""
app.py — FastAPI application entry point.

All API routes are defined here. The app manages a single global state
(vector store, retriever, LLM chain, summarizer, etc.) that is replaced
on each successful ingestion.
"""

from __future__ import annotations
import json
import logging
import os
from collections import Counter
from threading import Lock
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from backend.config import PROJECT_ROOT, GROQ_API_KEY
from groq import APIError
from backend.models.schemas import (
    IngestRequest, IngestResponse,
    ChatRequest, ChatResponse, ChatMessage, CodeReference,
    FilesResponse, FileInfo,
    RepoSummaryResponse, FileSummaryRequest, FileSummaryResponse,
    BugDetectionResponse, BugIssue,
    DependencyResponse, DependencyEdge,
    HealthResponse, ResetResponse,
)
from backend.ingestion.repo_loader import RepoLoader
from backend.ingestion.file_filter import FileFilter
from backend.ingestion.parser import CodeParser
from backend.chunking.smart_chunker import SmartChunker
from backend.embeddings.vector_store import VectorStore
from backend.retrieval.query_processor import QueryProcessor
from backend.retrieval.retriever import Retriever
from backend.generation.llm_chain import LLMChain
from backend.analysis.summarizer import Summarizer
from backend.analysis.bug_detector import BugDetector
from backend.analysis.dependency_mapper import DependencyMapper

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("app")

# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app):
    await run_in_threadpool(restore_repository)
    yield


app = FastAPI(
    title="CodeAtlas API",
    description="RAG-powered codebase Q&A with Tree-sitter parsing and FAISS retrieval.",
    version="1.0.0",
    lifespan=lifespan,
)

@app.exception_handler(APIError)
async def ai_error_handler(request, error):
    logger.error("AI provider request failed", exc_info=error)
    return JSONResponse(status_code=502, content={
        "detail": "The AI provider could not complete the request. Check your API key, model, quota, and network, then retry."
    })


# Allow frontend to call the API from the same origin (served by FastAPI)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Global application state
# ---------------------------------------------------------------------------

class AppState:
    def __init__(self):
        self.operation_lock = Lock()
        self.vector_store = VectorStore()
        self.retriever: Optional[Retriever] = None
        self.llm_chain = LLMChain()
        self.query_processor = QueryProcessor()
        self.summarizer: Optional[Summarizer] = None
        self.repo_name: str = ""
        self.repo_path: str = ""
        self.ingested_files: list[Path] = []
        self.ingestion_progress: dict = {"status": "idle", "message": "", "progress": 0}

    @property
    def is_ready(self) -> bool:
        return self.vector_store.is_loaded and self.retriever is not None

    def reset(self):
        self.vector_store.clear()
        self.llm_chain.clear_all()
        self.retriever = None
        self.summarizer = None
        self.repo_name = ""
        self.repo_path = ""
        self.ingested_files = []
        self.ingestion_progress = {"status": "idle", "message": "", "progress": 0}


state = AppState()

# ---------------------------------------------------------------------------
# Try to auto-load existing vector store on startup
# ---------------------------------------------------------------------------
def restore_repository():
    if not GROQ_API_KEY:
        logger.warning("GROQ_API_KEY is not set. Indexing and static analysis are available; AI chat and summaries need a key.")
    loaded = state.vector_store.load()
    if loaded:
        state.repo_name = state.vector_store.repository.get("name", "Loaded repository")
        state.repo_path = state.vector_store.repository.get("path", "")
        state.ingested_files = [Path(name) for name in sorted({c.file_path for c in state.vector_store.chunks})]
        state.retriever = Retriever(state.vector_store)
        state.summarizer = Summarizer(state.vector_store.chunks)
        logger.info("Auto-loaded existing vector store (%d chunks).", state.vector_store.num_chunks)


def repository_operation():
    """Serialize repository work while health and progress remain accessible."""
    if not state.operation_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Another repository request is running. Try again when it finishes.")
    try:
        yield
    finally:
        state.operation_lock.release()


def require_ai():
    if not GROQ_API_KEY:
        raise HTTPException(status_code=503, detail="Set GROQ_API_KEY in .env and restart CodeAtlas to enable AI chat and summaries.")


# ---------------------------------------------------------------------------
# Serve Frontend
# ---------------------------------------------------------------------------
frontend_path = PROJECT_ROOT / "frontend"
if frontend_path.exists():
    app.mount("/static", StaticFiles(directory=str(frontend_path)), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_frontend():
        return FileResponse(str(frontend_path / "index.html"))


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@app.get("/api/health", response_model=HealthResponse, tags=["system"])
async def health():
    return HealthResponse(
        status="ok",
        vector_store_loaded=state.is_ready,
        total_chunks=state.vector_store.num_chunks,
        repo_name=state.repo_name or None,
        ai_configured=bool(GROQ_API_KEY),
    )


@app.get("/api/ingest/progress", tags=["ingestion"])
async def ingest_progress():
    return state.ingestion_progress


# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------

@app.post("/api/ingest", response_model=IngestResponse, tags=["ingestion"], dependencies=[Depends(repository_operation)])
def ingest(request: IngestRequest):
    """Return final indexing statistics. Progress is available during this request."""
    try:
        return _run_ingestion(request)
    except (ValueError, FileNotFoundError, NotADirectoryError) as error:
        state.ingestion_progress = {"status": "error", "message": str(error), "progress": 0}
        raise HTTPException(status_code=400, detail=str(error)) from error
    except ImportError as error:
        message = "A backend dependency is missing. Run setup_backend.cmd, then restart CodeAtlas."
        state.ingestion_progress = {"status": "error", "message": message, "progress": 0}
        logger.exception("Missing ingestion dependency")
        raise HTTPException(status_code=503, detail=message) from error
    except Exception as error:
        message = "Repository indexing failed. Check the backend terminal for details."
        state.ingestion_progress = {"status": "error", "message": message, "progress": 0}
        logger.exception("Ingestion failed")
        raise HTTPException(status_code=500, detail=message) from error


def _run_ingestion(request: IngestRequest) -> IngestResponse:
    """Core ingestion pipeline."""
    state.ingestion_progress = {"status": "running", "message": "Loading repository...", "progress": 5}

    # 1. Load repo
    loader = RepoLoader()
    repo_path, repo_name = loader.load(
        repo_url=request.repo_url,
        local_path=request.local_path,
        branch=request.branch or "main",
    )
    state.ingestion_progress = {"status": "running", "message": "Scanning files...", "progress": 15}

    # 2. Filter files
    file_filter = FileFilter()
    files = file_filter.collect(repo_path)
    if not files:
        raise ValueError("No supported source files found in the repository.")

    # 3. Parse with Tree-sitter
    state.ingestion_progress = {"status": "running", "message": f"Parsing {len(files)} files...", "progress": 30}
    parser = CodeParser()
    all_blocks = []
    for fpath in files:
        language = file_filter.get_language(fpath)
        blocks = parser.parse_file(fpath, language)
        all_blocks.extend(blocks)

    if not all_blocks:
        raise ValueError("Could not extract any code blocks from the repository.")

    # 4. Smart chunking
    state.ingestion_progress = {"status": "running", "message": "Chunking code blocks...", "progress": 50}
    chunker = SmartChunker()
    chunks = chunker.chunk_blocks(all_blocks)

    # 5. Build vector store
    state.ingestion_progress = {"status": "running", "message": f"Embedding {len(chunks)} chunks...", "progress": 65}
    new_store = VectorStore()
    new_store.repository = {"name": repo_name, "path": str(repo_path)}
    new_store.build(chunks)

    # 6. Update global state
    new_retriever = Retriever(new_store)
    new_summarizer = Summarizer(chunks)
    state.vector_store = new_store
    state.retriever = new_retriever
    state.summarizer = new_summarizer
    state.llm_chain.clear_all()
    state.repo_name = repo_name
    state.repo_path = str(repo_path)
    state.ingested_files = files
    state.ingestion_progress = {"status": "done", "message": "Ingestion complete!", "progress": 100}

    # Collect stats
    languages = list({file_filter.get_language(f) for f in files})
    return IngestResponse(
        status="success",
        message=f"Repository '{repo_name}' ingested successfully.",
        files_processed=len(files),
        chunks_created=len(chunks),
        repo_name=repo_name,
        languages=languages,
    )


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------

@app.post("/api/chat", response_model=ChatResponse, tags=["chat"], dependencies=[Depends(repository_operation)])
def chat(request: ChatRequest):
    """Ask a question about the ingested codebase."""
    require_ai()
    if not state.is_ready:
        raise HTTPException(status_code=400, detail="No repository ingested yet. Please ingest a repo first.")

    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    try:
        # Process query
        intent, rewritten_query = state.query_processor.process(request.query)

        # Retrieve relevant chunks
        results, confidence = state.retriever.retrieve(rewritten_query)

        if not results:
            raise HTTPException(status_code=404, detail="No relevant code found for this query.")

        # Convert external history
        history = [{"role": m.role, "content": m.content} for m in request.history]

        # Generate answer
        answer, included_chunks, tokens_used = state.llm_chain.generate(
            query=request.query,
            results=results,
            intent=intent,
            session_id=request.session_id or "default",
            external_history=history,
        )

        # Build reference objects
        references = []
        included_ids = {chunk.chunk_id for chunk in included_chunks}
        for chunk, score in results:
            if chunk.chunk_id not in included_ids:
                continue
            snippet_lines = chunk.text.split("\n\n", 1)[-1].splitlines()[:10]
            references.append(
                CodeReference(
                    file=chunk.file_path,
                    start_line=chunk.start_line,
                    end_line=chunk.end_line,
                    chunk_type=chunk.chunk_type,
                    name=chunk.name,
                    language=chunk.language,
                    snippet="\n".join(snippet_lines),
                    similarity_score=round(score, 4),
                )
            )

        return ChatResponse(
            answer=answer,
            references=references,
            intent=intent,
            confidence=round(confidence, 4),
            tokens_used=tokens_used,
            session_id=request.session_id or "default",
        )

    except (HTTPException, APIError):
        raise
    except Exception as e:
        logger.error("Chat error: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------

@app.get("/api/files", response_model=FilesResponse, tags=["files"], dependencies=[Depends(repository_operation)])
def list_files():
    """List all indexed files with metadata."""
    if not state.is_ready:
        raise HTTPException(status_code=400, detail="No repository ingested yet.")

    file_filter = FileFilter()
    file_chunk_counts: Counter = Counter()
    file_languages: dict[str, str] = {}

    for chunk in state.vector_store.chunks:
        file_chunk_counts[chunk.file_path] += 1
        file_languages[chunk.file_path] = chunk.language

    files = []
    for fpath_str, count in sorted(file_chunk_counts.items()):
        fpath = Path(fpath_str)
        try:
            size = fpath.stat().st_size
        except OSError:
            size = 0
        files.append(
            FileInfo(
                path=fpath_str,
                language=file_languages.get(fpath_str, "unknown"),
                size_bytes=size,
                num_chunks=count,
            )
        )

    return FilesResponse(
        files=files,
        total_files=len(files),
        total_chunks=state.vector_store.num_chunks,
        repo_name=state.repo_name,
    )


# ---------------------------------------------------------------------------
# Summaries
# ---------------------------------------------------------------------------

@app.get("/api/summary", response_model=RepoSummaryResponse, tags=["summaries"], dependencies=[Depends(repository_operation)])
def repo_summary():
    """Get a high-level summary of the entire repository."""
    require_ai()
    if not state.is_ready:
        raise HTTPException(status_code=400, detail="No repository ingested yet.")

    chunks = state.vector_store.chunks
    file_languages = {chunk.file_path: chunk.language for chunk in chunks}
    lang_counts: Counter = Counter(file_languages.values())
    top_files_counter: Counter = Counter()
    for c in chunks:
        top_files_counter[c.file_path] += 1

    summary = state.summarizer.summarize_repo(state.repo_name)

    return RepoSummaryResponse(
        repo_name=state.repo_name,
        summary=summary,
        total_files=len(set(c.file_path for c in chunks)),
        total_chunks=len(chunks),
        languages=dict(lang_counts),
        top_files=[fp for fp, _ in top_files_counter.most_common(10)],
    )


@app.post("/api/file-summary", response_model=FileSummaryResponse, tags=["summaries"], dependencies=[Depends(repository_operation)])
def file_summary(request: FileSummaryRequest):
    """Get a detailed summary of a specific file."""
    require_ai()
    if not state.is_ready:
        raise HTTPException(status_code=400, detail="No repository ingested yet.")

    info = state.summarizer.summarize_file(request.file_path)
    if "error" in info:
        raise HTTPException(status_code=404, detail=info["error"])

    return FileSummaryResponse(**info)


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------

@app.get("/api/analyze/bugs", response_model=BugDetectionResponse, tags=["analysis"], dependencies=[Depends(repository_operation)])
def detect_bugs():
    """Run static analysis to detect bugs and code smells."""
    if not state.is_ready:
        raise HTTPException(status_code=400, detail="No repository ingested yet.")

    detector = BugDetector(state.vector_store.chunks)
    issues = detector.detect()
    files_scanned = len(set(c.file_path for c in state.vector_store.chunks))

    return BugDetectionResponse(
        issues=[
            BugIssue(
                severity=i.severity,
                category=i.category,
                file=i.file,
                line=i.line,
                description=i.description,
                suggestion=i.suggestion,
            )
            for i in issues
        ],
        total=len(issues),
        files_scanned=files_scanned,
    )


@app.get("/api/analyze/dependencies", response_model=DependencyResponse, tags=["analysis"], dependencies=[Depends(repository_operation)])
def dependency_map():
    """Return the import dependency graph for the indexed codebase."""
    if not state.is_ready:
        raise HTTPException(status_code=400, detail="No repository ingested yet.")

    mapper = DependencyMapper(state.vector_store.chunks)
    graph = mapper.build_graph()

    return DependencyResponse(
        edges=[DependencyEdge(**e) for e in graph["edges"]],
        nodes=graph["nodes"],
        total_edges=len(graph["edges"]),
    )


# ---------------------------------------------------------------------------
# Reset
# ---------------------------------------------------------------------------

@app.delete("/api/reset", response_model=ResetResponse, tags=["system"], dependencies=[Depends(repository_operation)])
def reset():
    """Clear the vector store and all session memory."""
    state.reset()
    return ResetResponse(status="ok", message="All data cleared. Ready for a new repository.")
