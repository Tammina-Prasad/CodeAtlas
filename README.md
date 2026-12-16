# 🔭 CodeLens AI — Intelligent Codebase Assistant

> A **production-grade RAG system** for understanding any GitHub repository through natural language Q&A. Powered by **Tree-sitter**, **FAISS**, **OpenAI GPT-4o-mini**, and **LangChain**.

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green?logo=fastapi)
![OpenAI](https://img.shields.io/badge/OpenAI-GPT--4o--mini-purple?logo=openai)
![FAISS](https://img.shields.io/badge/VectorDB-FAISS-orange)
![Tree-sitter](https://img.shields.io/badge/Parser-Tree--sitter-red)

---

## ✨ Features

| Feature | Description |
|---|---|
| 🌲 **Tree-sitter Parsing** | Extracts functions, classes, and methods using real ASTs — not naive text splitting |
| 🔍 **Semantic Search + MMR** | FAISS with Maximal Marginal Relevance for diverse, relevant code retrieval |
| 📍 **File + Line References** | Every answer cites exact `file.py lines 45–78` — no hallucination |
| 🧠 **Chat Memory** | Multi-turn conversation with rolling window memory |
| 🎯 **Query Intent Classification** | Detects: explanation / bug / architecture / refactor / general |
| 📋 **Repo + File Summaries** | LLM-powered summaries of the entire repo and each file |
| 🐛 **Bug Detection** | Static analysis for anti-patterns, hardcoded secrets, broad exceptions |
| 🗺️ **Dependency Map** | Visual import graph across the whole codebase |
| 📊 **Confidence Scores** | Cosine similarity scores on every retrieved chunk |

---

## 🚀 Quick Start

### 1. Prerequisites

- **Python 3.10+**
- **OpenAI API key** → [Get one here](https://platform.openai.com/api-keys)
- **Git** (for cloning repos)

### 2. Clone & setup

```bash
cd d:\RAG2
```

### 3. Configure API key

```bash
# Copy the example env file
copy .env.example .env
```

Edit `.env` and set:
```
OPENAI_API_KEY=sk-your-actual-key-here
```

### 4. Run!

```bash
python run.py
```

This will:
1. ✅ Install all dependencies automatically
2. 🚀 Start FastAPI at `http://localhost:8000`
3. 🌐 Open the browser automatically

---

## 🏗️ Architecture

```
d:\RAG2\
├── backend/
│   ├── app.py                    ← FastAPI endpoints
│   ├── config.py                 ← Settings & prompts
│   ├── ingestion/
│   │   ├── repo_loader.py        ← GitHub clone / local path
│   │   ├── file_filter.py        ← Extension whitelist + dir ignore
│   │   └── parser.py             ← Tree-sitter AST extraction
│   ├── chunking/
│   │   └── smart_chunker.py      ← Function/class-level chunking
│   ├── embeddings/
│   │   └── vector_store.py       ← FAISS + OpenAI embeddings
│   ├── retrieval/
│   │   ├── query_processor.py    ← Intent classifier + query rewriter
│   │   └── retriever.py          ← MMR retrieval + confidence
│   ├── generation/
│   │   ├── context_builder.py    ← Token-safe context assembly
│   │   └── llm_chain.py          ← GPT-4o-mini RAG chain + memory
│   └── analysis/
│       ├── summarizer.py         ← File + repo LLM summaries
│       ├── bug_detector.py       ← Static pattern analysis
│       └── dependency_mapper.py  ← Import graph builder
└── frontend/
    ├── index.html                ← SPA shell
    ├── app.js                    ← Router + API client + state
    ├── css/styles.css            ← Dark glassmorphism design system
    └── components/
        ├── landing.js            ← Hero page
        ├── sidebar.js            ← Navigation + file tree
        ├── chat.js               ← ChatGPT-style chat
        ├── references.js         ← Ingest panel + progress
        └── summaries.js          ← Summaries + analysis + dep graph
```

---

## 📡 API Reference

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/ingest` | Ingest a repository |
| `GET ` | `/api/ingest/progress` | Poll ingestion progress |
| `POST` | `/api/chat` | Ask a question |
| `GET ` | `/api/files` | List indexed files |
| `GET ` | `/api/summary` | Repository overview |
| `POST` | `/api/file-summary` | Summary for one file |
| `GET ` | `/api/analyze/bugs` | Bug detection |
| `GET ` | `/api/analyze/dependencies` | Dependency graph |
| `GET ` | `/api/health` | Health check |
| `DELETE` | `/api/reset` | Clear all data |

Interactive docs: `http://localhost:8000/docs`

---

## ⚙️ Configuration

| Variable | Default | Description |
|---|---|---|
| `OPENAI_API_KEY` | — | **Required** — OpenAI API key |
| `CHAT_MODEL` | `gpt-4o-mini` | LLM model for chat and analysis |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Embedding model |
| `TOP_K` | `8` | Chunks retrieved per query |
| `MMR_LAMBDA` | `0.6` | Diversity factor (0–1) |
| `MAX_CONTEXT_TOKENS` | `12000` | Max tokens sent to LLM |
| `MAX_CHUNK_TOKENS` | `512` | Max tokens per chunk |

---

## 🌍 Supported Languages

Python · JavaScript · TypeScript · Java · Go · Rust · C · C++ · C# · Ruby · PHP · Kotlin · Swift

---

## 🛡️ Design Principles

- **No hallucination**: Answers are grounded ONLY in retrieved code chunks
- **No naive chunking**: Every chunk maps to a real code structure (function/class/method)
- **No missing references**: Every claim cites `file:line`
- **Production patterns**: Typed schemas, structured logging, graceful error handling, retry logic

---

## 📄 License

MIT — use freely for personal, academic, and commercial projects.
