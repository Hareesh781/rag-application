"""Search index small enough for the browser to keep and send with each question."""
import base64
from concurrent.futures import ThreadPoolExecutor
import os

import httpx
import numpy as np
import pymupdf
from langchain_core.documents import Document
from rank_bm25 import BM25Okapi

from backend.services.text_splitter import split_documents

MAX_CHUNKS = 3000  # About 3 MB of JSON, under Vercel's 4.5 MB request limit.
DIMENSIONS = 256
BATCH_SIZE = 100  # Gemini's limit for one embedding request.
MODEL = "models/gemini-embedding-001"


class BusyError(Exception):
    def __str__(self):
        return "The Gemini free limit was reached. Wait a minute and try again."


def _embed(texts, task):
    def request(batch):
        response = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/{MODEL}:batchEmbedContents",
            headers={"x-goog-api-key": os.environ["GOOGLE_API_KEY"]},
            json={"requests": [
                {"model": MODEL, "content": {"parts": [{"text": text}]}, "taskType": task, "outputDimensionality": DIMENSIONS}
                for text in batch
            ]},
            timeout=30,
        )
        if response.status_code == 429:
            raise BusyError
        response.raise_for_status()
        return [item["values"] for item in response.json()["embeddings"]]

    batches = [texts[start:start + BATCH_SIZE] for start in range(0, len(texts), BATCH_SIZE)]
    with ThreadPoolExecutor(4) as pool:
        vectors = np.array([vector for result in pool.map(request, batches) for vector in result])
    # Shortened Gemini vectors are not unit length, so cosine search needs this.
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def build_index(content):
    try:
        with pymupdf.open(stream=content, filetype="pdf") as pdf:
            pages = [Document(page_content=page.get_text()) for page in pdf]
    except Exception as error:
        raise ValueError("This PDF could not be opened. It may be damaged or password-protected.") from error
    texts = [chunk.page_content for chunk in split_documents(pages) if chunk.page_content.strip()]
    if not texts:
        raise ValueError("This PDF contains no readable text. Scanned PDFs need OCR first.")
    if len(texts) > MAX_CHUNKS:
        raise ValueError("This PDF has too much text for the hosted version. Try a shorter one.")
    # One byte per dimension keeps the index small with almost no loss in ranking.
    vectors = _embed(texts, "RETRIEVAL_DOCUMENT")
    vectors = np.round(vectors / np.abs(vectors).max(axis=1, keepdims=True) * 127).astype(np.int8)
    return [{"text": text, "vector": base64.b64encode(vector.tobytes()).decode()} for text, vector in zip(texts, vectors)]


def search(question, index, k=8):
    """Combine meaning (vectors) and exact words (BM25), as the local app does."""
    texts = [chunk["text"] for chunk in index]
    vectors = np.stack([np.frombuffer(base64.b64decode(chunk["vector"]), dtype=np.int8) for chunk in index]).astype(float)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True) + 1e-9
    similarity = vectors @ _embed([question], "RETRIEVAL_QUERY")[0]
    words = BM25Okapi([text.lower().split() for text in texts]).get_scores(question.lower().split())

    scores = {}
    for ranking in (similarity, words):
        for rank, position in enumerate(np.argsort(-ranking)[:k], start=1):
            scores[position] = scores.get(position, 0) + 1 / (60 + rank)
    return [texts[position] for position in sorted(scores, key=scores.get, reverse=True)[:k]]
