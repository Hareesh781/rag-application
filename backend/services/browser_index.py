"""Search index small enough for the browser to keep and send with each question."""
import base64
import json
import os
import re

import httpx
import numpy as np
import pymupdf
from langchain_text_splitters import RecursiveCharacterTextSplitter
from rank_bm25 import BM25Okapi

MAX_INDEX_MB = 4  # Vercel rejects request bodies over 4.5 MB.
DIMENSIONS = 256
# Gemini's free plan embeds 100 texts a minute, shared by all visitors. Longer PDFs
# get larger chunks to stay under it, and past that they are searched by words only.
MAX_VECTORS = 90
CHUNK_SIZES = (500, 1000, 2000)
MODEL = "models/gemini-embedding-001"


class BusyError(Exception):
    def __str__(self):
        return "The Gemini free limit was reached. Wait a minute and try again."


def _embed(texts, task):
    response = httpx.post(
        f"https://generativelanguage.googleapis.com/v1beta/{MODEL}:batchEmbedContents",
        headers={"x-goog-api-key": os.environ["GOOGLE_API_KEY"]},
        json={"requests": [
            {"model": MODEL, "content": {"parts": [{"text": text}]}, "taskType": task, "outputDimensionality": DIMENSIONS}
            for text in texts
        ]},
        timeout=30,
    )
    if response.status_code == 429:
        raise BusyError
    response.raise_for_status()
    vectors = np.array([item["values"] for item in response.json()["embeddings"]])
    # Shortened Gemini vectors are not unit length, so cosine search needs this.
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def _split(content_text):
    for size in CHUNK_SIZES:
        splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=size // 10)
        texts = [text for text in splitter.split_text(content_text) if text.strip()]
        if len(texts) <= MAX_VECTORS:
            break
    return texts


def _encode_vectors(texts):
    """One byte per dimension keeps the index small with almost no loss in ranking."""
    if len(texts) > MAX_VECTORS:
        return [""] * len(texts)
    try:
        vectors = _embed(texts, "RETRIEVAL_DOCUMENT")
    except BusyError:
        return [""] * len(texts)
    vectors = np.round(vectors / np.abs(vectors).max(axis=1, keepdims=True) * 127).astype(np.int8)
    return [base64.b64encode(vector.tobytes()).decode() for vector in vectors]


def build_index(content):
    try:
        with pymupdf.open(stream=content, filetype="pdf") as pdf:
            content_text = "".join(page.get_text() for page in pdf)
    except Exception as error:
        raise ValueError("This PDF could not be opened. It may be damaged or password-protected.") from error
    texts = _split(content_text)
    if not texts:
        raise ValueError("This PDF contains no readable text. Scanned PDFs need OCR first.")
    index = [{"text": text, "vector": vector} for text, vector in zip(texts, _encode_vectors(texts))]
    if len(json.dumps(index, ensure_ascii=False).encode()) > MAX_INDEX_MB * 1024 * 1024:
        raise ValueError("This PDF has too much text for the hosted version. Try a shorter one.")
    return index


def _words(text):
    return re.findall(r"\w+", text.lower())


def _word_scores(question, index):
    return BM25Okapi([_words(chunk["text"]) for chunk in index]).get_scores(_words(question))


def _meaning_scores(question, index):
    """Similarity per chunk, or None when no chunk has a vector or Gemini is busy."""
    with_vectors = [position for position, chunk in enumerate(index) if chunk["vector"]]
    if not with_vectors:
        return None
    try:
        query = _embed([question], "RETRIEVAL_QUERY")[0]
    except BusyError:
        return None
    vectors = np.stack([
        np.frombuffer(base64.b64decode(index[position]["vector"]), dtype=np.int8) for position in with_vectors
    ]).astype(float)
    scores = np.full(len(index), -1.0)
    scores[with_vectors] = vectors @ query / (np.linalg.norm(vectors, axis=1) + 1e-9)
    return scores


def search(question, index, k=8):
    """Combine meaning (vectors) and exact words (BM25), as the local app does."""
    combined = {}
    for ranking in (_meaning_scores(question, index), _word_scores(question, index)):
        if ranking is None:
            continue
        for rank, position in enumerate(np.argsort(-ranking)[:k], start=1):
            combined[position] = combined.get(position, 0) + 1 / (60 + rank)
    return [index[position]["text"] for position in sorted(combined, key=combined.get, reverse=True)[:k]]
