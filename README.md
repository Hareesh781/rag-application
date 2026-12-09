# Hareesh RAG Application

A small React frontend for the existing Python RAG application. Upload PDFs in the sidebar, ask questions, and remove documents when you no longer need them.

The core approach stays the same:

`PDF → text chunks → local embeddings / Chroma → hybrid vector + BM25 search → Gemini answer`

## Setup

Run Python commands from this project root, not from inside `backend`.

```bash
python3 -m venv rag_env
source rag_env/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

If `rag_env` and `.env` already exist, keep them: activate the environment and install any missing requirements. Do not overwrite your API key. `python-multipart` is required for uploads.

Set `GOOGLE_API_KEY` in `.env`. `GEMINI_MODEL` is optional and preserves your previous default when omitted. If the model is unavailable to your Google account, set an available model name and restart the backend.

## Run

Terminal 1, from the project root:

```bash
source rag_env/bin/activate
python -m uvicorn backend.main:app --reload --port 8000
```

Terminal 2:

```bash
cd frontend
npm install
npm run dev
```

Open the URL Vite prints, normally http://localhost:5173. Vite proxies `/api` to `http://127.0.0.1:8000`; the Google key stays in the backend. Use a Node version supported by Vite 8 (Node 20.19+ or 22.12+).

## Documents

- Use **Upload document** in the sidebar to add a readable PDF up to 10 MB. Processing finishes before the document is marked ready. First use may download the embedding model.
- PDFs are parsed, split and embedded once at upload, not for every question. The same uploaded file is identified by its content and is not indexed twice.
- Questions search all documents currently listed in the sidebar. Scanned/image-only PDFs need OCR before upload; this app does not add OCR.
- **Remove** deletes that document's indexed chunks and its uploaded copy. It also invalidates retrieval/answer caches. Other documents remain available.
- Your original sample PDF is initially listed if it exists. It reuses its legacy index, or is indexed on first question if necessary. Removing it removes it from search but preserves your original PDF on disk. It stays removed after a restart.
- Uploads and their catalog are stored under `backend/data/`; Chroma stays in `backend/chroma_db/`. Both are local data and ignored by Git. Keep both folders together when backing up the knowledge base.

The original sample is `backend/sample_data/Golla_Hareesh_resume_FDE.pdf`. It is ignored by Git as a private document. New users can upload their own PDFs instead; that sample is optional. The old manual indexing script is still available, but sidebar uploads handle indexing automatically.

## Why answers are faster

Previously every question made a Gemini query-rewriting call, up to three sequential hybrid searches, cross-encoder reranking, then another Gemini answer call. The first request also loaded the large reranking model.

The default now performs one hybrid search and one Gemini answer call. The provider request has a 30-second timeout and uses one attempt instead of the library default of up to six, so provider failures do not silently trigger a long retry cycle. Vector and BM25 results are combined locally. The BM25 index is reused until documents change; the larger reranker loads only when enabled. Up to 64 repeated identical questions are cached in memory, with cache keys tied to document changes so deleted/added content cannot reuse stale answers.

For complex questions, the original extra steps remain available:

```dotenv
RAG_QUERY_REWRITING=true
RAG_RERANKING=true
```

Leave these absent or `false` for the fast default. Restart the backend after changing `.env`. Local model downloads/first loading and Google/network response time can still make an uncached first answer slower; no fixed speed improvement is guaranteed.

## Chat

Your messages appear on the right; RAG answers appear on the left. Enter sends, Shift+Enter adds a line. Suggested questions fill the input. Clear chat clears displayed history, not stored documents. Each question is independent; earlier messages are not passed as conversational context.

Choose **Answer source** above the input:

- **Auto**: public factual questions can use general knowledge; document-specific questions stay grounded. With PDFs present, one retrieval supplies evidence to the same answer call; there is no separate LLM classification request. Explicit document references are always routed to grounded answers.
- **Documents only**: answers must come from uploaded PDFs. Missing information produces an explicit not-found answer, never a general-knowledge fallback.
- **General knowledge**: bypasses PDF search/embedding loading and uses model knowledge. Private/document-specific facts are not invented.

Answers are labeled `General knowledge:` or `From your documents:`. General knowledge does **not** perform live web search. For guaranteed grounding, select Documents only. Without PDFs, Auto can still answer general questions; explicit document requests require an upload. Cached answers are separated by source mode as well as document changes.

## API

- `GET /` and `GET /api/health` — health only, without loading models or checking the Google key.
- `GET /api/documents` — current document list.
- `POST /api/documents` — multipart PDF in field `file`; responds after indexing.
- `DELETE /api/documents/{id}` — remove a document by its returned ID.
- `POST /api/ask` — `{"question": "What does the document say?", "mode": "auto"}` → `{"answer": "..."}`. Empty questions and questions over 2,000 characters are rejected.
- http://localhost:8000/docs — interactive API documentation.

This is a local, single-workspace application. All listed documents belong to the same knowledge base; the default single backend process coordinates document changes with questions.

## Build and manual scripts

```bash
cd frontend
npm run build
npm run preview
```

Keep the backend running for preview. The existing `backend/test_*.py` files are manual learning scripts, not an isolated unit-test suite. Some call Google, download models, or write to Chroma. Run them individually rather than executing the whole directory as tests. Do not repeatedly run the old indexing script, which can add duplicate legacy chunks.

Frontend layout inspired by [Mini AI Knowledge Bot](https://github.com/tharunkumar171717/Mini-AI-Knowledge-Bot/tree/main/frontend); the app uses your original Python retrieval services.
