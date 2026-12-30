# RAG Application

A PDF question-answering application with a React frontend and Python backend. Upload PDFs in the sidebar, ask questions, and remove documents when you no longer need them.

The application uses the following retrieval pipeline:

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

Set `GOOGLE_API_KEY` in `.env`. Set `GEMINI_MODEL` to override the default model. If the model is unavailable to your Google account, set an available model name and restart the backend.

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
- An optional local sample PDF is listed if configured and present. It uses an existing index or is indexed on the first question. Removing it removes it from search but preserves the sample file on disk. It stays removed after a restart.
- Uploads and their catalog are stored under `backend/data/`; Chroma stays in `backend/chroma_db/`. Both are local data and ignored by Git. Keep both folders together when backing up the knowledge base.

Upload PDFs through the sidebar to index them automatically. Private sample documents, uploads, and generated indexes are excluded from Git.

## Retrieval and performance

The default performs one hybrid search and one Gemini answer call. Provider requests have a 30-second timeout and use one attempt. Vector and BM25 results are combined locally. The BM25 index is reused until documents change; the reranker loads only when enabled. Up to 64 repeated identical questions are cached in memory, with cache keys tied to document changes.

For complex questions, enable query rewriting and reranking:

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

## Hosted version (Vercel)

`vercel.json` builds the frontend and runs `api/index.py` for `/api/*`. It differs from the local app because serverless functions keep no files and cannot fit the local embedding model:

- **Embeddings** come from `gemini-embedding-001` instead of a local model. Search still combines vectors and BM25, and answers use the same prompts.
- **Documents stay in the visitor's browser** (IndexedDB). The server stores nothing, so visitors never see each other's files. The browser sends its search index with each question.
- Gemini's free plan embeds 100 texts a minute, shared by all visitors. Longer PDFs get larger chunks, and past the limit a document is searched by keywords only. Its card then says "keyword search"; remove it and upload it again later for full search.
- PDFs can be up to 4 MB, because Vercel limits request size. Query rewriting and reranking are not available.

To deploy, import the repository in Vercel with the **Other** preset and add `GOOGLE_API_KEY` as an environment variable. `GEMINI_MODEL` is optional. Everyone who opens the site uses that key's quota.

## Build and manual scripts

```bash
cd frontend
npm run build
npm run preview
```

Keep the backend running for preview. The `backend/test_*.py` files are manual diagnostic scripts. Some call Google, download models, or write to Chroma. Run them individually rather than executing the whole directory as tests. Repeatedly running the manual indexing script can add duplicate chunks.
