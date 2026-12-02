# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands
- Install: `uv sync` (Python >=3.13; deps pinned in pyproject.toml). Windows: use Git Bash.
- Run: `./run.sh`, or `cd backend && uv run uvicorn app:app --reload --port 8000`. Must start from `backend/`: code uses relative paths `../docs`, `../frontend`, `./chroma_db`.
- App at http://localhost:8000, Swagger at /docs.
- Needs `ANTHROPIC_API_KEY` in `.env` (see `.env.example`).
- No tests, linter or build step exist. `main.py` at the root is an unused stub.
- Reset the vector DB: delete `backend/chroma_db/` and restart (startup re-indexes `docs/`).

## Architecture
FastAPI backend (`backend/`) serves a static vanilla-JS frontend (`frontend/`) and a RAG chat API. Backend modules import each other as top-level modules (no package), so run from `backend/`.

Query flow (`POST /api/query`): `app.py` -> `RAGSystem.query` (rag_system.py) -> `AIGenerator.generate_response` -> Claude with the `search_course_content` tool -> `ToolManager` -> `CourseSearchTool` -> `VectorStore.search` -> Claude again -> answer + sources.

Key design points that span files:
- **Tool-based RAG, not pre-retrieval.** Claude decides whether to search. `_handle_tool_execution` in ai_generator.py does exactly one tool round: the second Claude call omits `tools`, which enforces "one search max". Adding multi-round tool use means changing that method.
- **Sources side channel.** `CourseSearchTool.last_sources` is set during the tool call; `RAGSystem.query` reads then resets it via `ToolManager`. State is per tool instance (shared across requests).
- **Two Chroma collections** (vector_store.py): `course_catalog` (one doc per course, id = title, `lessons_json` metadata) used to fuzzy-resolve course names, and `course_content` (chunks, metadata `course_title`, `lesson_number`, `chunk_index`) searched with an optional `where` filter.
- **Course title is the unique ID.** Startup (`app.py` startup event -> `add_course_folder`) skips any course whose title already exists, so edited docs are not re-indexed without clearing chroma_db.
- **Document format** (document_processor.py): `docs/*.txt` must start with `Course Title:`, `Course Link:`, `Course Instructor:` lines, then `Lesson N: title` markers each optionally followed by `Lesson Link:`. Despite accepting .pdf/.docx, files are read as plain UTF-8 text. Chunking is sentence-based (800 chars, 100 overlap, config.py). Chunk context prefix differs between the last lesson and earlier lessons.
- **Sessions** (session_manager.py) are in-memory only; history is injected into the system prompt as text (last `MAX_HISTORY`*2 messages), not as message turns.
- All tunables (model id, chunk size, max results, history) live in `backend/config.py`.
