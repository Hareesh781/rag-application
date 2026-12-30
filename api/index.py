"""Hosted API for Vercel.

Serverless functions keep no files, so nothing is stored here. An upload is
returned as a small search index, the visitor's browser keeps it, and each
question sends it back. Visitors never see each other's documents.
"""
import hashlib
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from backend.main import QuestionRequest, _answer_mode
from backend.services.browser_index import MAX_CHUNKS, BusyError, build_index, search

# Vercel rejects request bodies over 4.5 MB.
MAX_FILE_MB = 4

app = FastAPI(title="RAG Application (hosted)")


class Chunk(BaseModel):
    text: str = Field(max_length=1000)
    vector: str = Field(max_length=400)


class HostedQuestion(QuestionRequest):
    index: list[Chunk] = Field(default_factory=list, max_length=MAX_CHUNKS)


def _require_key():
    if not os.getenv("GOOGLE_API_KEY"):
        raise HTTPException(status_code=503, detail="The server has no GOOGLE_API_KEY yet. Add it in the Vercel project settings and redeploy.")


@app.get("/api/health")
def health():
    return {"message": "RAG backend is running!", "storage": "browser", "max_file_mb": MAX_FILE_MB, "max_chunks": MAX_CHUNKS}


@app.post("/api/documents")
def upload_document(file: UploadFile = File(...)):
    _require_key()
    name = Path((file.filename or "").replace("\\", "/")).name
    content = file.file.read(MAX_FILE_MB * 1024 * 1024 + 1)
    if not name.lower().endswith(".pdf") or not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Please upload a PDF file.")
    if len(content) > MAX_FILE_MB * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"Please upload a PDF smaller than {MAX_FILE_MB} MB.")
    try:
        index = build_index(content)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except BusyError as error:
        raise HTTPException(status_code=429, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=503, detail="Could not index the PDF. Please try again.") from error
    document = {"id": hashlib.sha256(content).hexdigest(), "name": name[:200], "status": "ready", "chunks": len(index)}
    return {"document": document, "index": index}


@app.post("/api/ask")
def ask(request: HostedQuestion):
    mode = _answer_mode(request.question, request.mode, bool(request.index))
    if mode == "documents" and not request.index:
        raise HTTPException(status_code=409, detail="Upload a PDF in the sidebar for a grounded document answer.")
    _require_key()
    try:
        from backend.services.llm import generate_answer

        context = ""
        if mode != "general":
            context = "\n\n".join(search(request.question, [chunk.model_dump() for chunk in request.index]))
        return {"answer": generate_answer(request.question, context, mode=mode)}
    except BusyError as error:
        raise HTTPException(status_code=429, detail=str(error)) from error
    except Exception as error:
        if "429" in str(error) or "RESOURCE_EXHAUSTED" in str(error):
            raise HTTPException(status_code=429, detail=str(BusyError())) from error
        raise HTTPException(status_code=503, detail="Could not generate an answer. Please try again.") from error
