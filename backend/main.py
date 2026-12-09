from functools import lru_cache
import os
import re
from typing import Literal
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator

from backend.services.documents import (
    MAX_FILE_SIZE, add_document, document_lock, ensure_documents_indexed,
    get_revision, list_documents, remove_document,
)

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

app = FastAPI(title="RAG Application")


class QuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    mode: Literal["auto", "documents", "general"] = "auto"

    @field_validator("question")
    @classmethod
    def validate_question(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Please enter a question.")
        return value


@app.get("/")
@app.get("/api/health")
def home():
    return {"message": "RAG backend is running!"}


@app.get("/api/documents")
def documents():
    return {"documents": list_documents()}


@app.post("/api/documents")
def upload_document(file: UploadFile = File(...)):
    try:
        content = file.file.read(MAX_FILE_SIZE + 1)
        return {"document": add_document(file.filename, content)}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=503, detail="Could not index the PDF. Check that it contains readable text and the embedding model is available.") from error


@app.delete("/api/documents/{document_id}")
def delete_document(document_id: str):
    try:
        remove_document(document_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Document not found.") from error
    except Exception as error:
        raise HTTPException(status_code=503, detail="Could not remove the document. Please try again.") from error
    return {"deleted": document_id}


def _answer_mode(question, mode, has_documents):
    if mode != "auto":
        return mode
    # Explicit document/private questions stay grounded even with no files.
    document_request = re.search(
        r"\b(my|our|uploaded|documents?|pdfs?|files?|resume|cv)\b|"
        r"\b(according to|based on|in the (report|manual|policy|contract))\b",
        question, re.IGNORECASE,
    )
    if document_request:
        return "documents"
    return "auto" if has_documents else "general"


@lru_cache(maxsize=64)
def _answer(question, revision, mode):
    if mode == "general":
        # Explicit general questions do not load embeddings or search the PDFs.
        from backend.services.llm import generate_answer
        return generate_answer(question, "", mode="general")
    from backend.services.rag_pipeline import ask_question
    return ask_question(question, mode=mode)


@app.post("/api/ask")
def ask(request: QuestionRequest):
    with document_lock:
        has_documents = bool(list_documents())
        mode = _answer_mode(request.question, request.mode, has_documents)
        if mode == "documents" and not has_documents:
            raise HTTPException(status_code=409, detail="Upload a PDF in the sidebar for a grounded document answer.")
        if not os.getenv("GOOGLE_API_KEY"):
            raise HTTPException(status_code=503, detail="Add GOOGLE_API_KEY to the project .env file and restart the backend.")
        try:
            if mode != "general":
                ensure_documents_indexed()
            revision = get_revision() if mode != "general" else 0
            answer = _answer(request.question, revision, mode)
        except Exception as error:
            raise HTTPException(
                status_code=503,
                detail="Could not generate an answer. Check the API key, model access, document index, and internet connection.",
            ) from error
        return {"answer": answer}
