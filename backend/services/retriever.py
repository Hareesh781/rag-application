from functools import lru_cache

from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document

from backend.services.vector_store import vector_store
from backend.services.documents import get_search_filter


def retrieve_documents(question: str, k: int = 3):
    search_filter = get_search_filter()
    if search_filter is None:
        return []
    return vector_store.similarity_search(question, k=k, filter=search_filter)


@lru_cache(maxsize=1)
def _keyword_retriever():
    search_filter = get_search_filter()
    if search_filter is None:
        return None
    stored = vector_store.get(where=search_filter, include=["documents", "metadatas"])
    unique = {}
    for text, metadata in zip(stored["documents"], stored["metadatas"]):
        if text and text.strip():
            unique[text] = Document(page_content=text, metadata=metadata or {})
    if not unique:
        return None
    return BM25Retriever.from_documents(list(unique.values()))


def clear_retriever_cache():
    _keyword_retriever.cache_clear()


def hybrid_search(question: str, k: int = 3):
    vector_results = retrieve_documents(question, k=k)
    keyword_retriever = _keyword_retriever()
    if keyword_retriever is not None:
        keyword_retriever.k = k
        keyword_results = keyword_retriever.invoke(question)
    else:
        keyword_results = []

    # Combine both rankings locally, without a second model call.
    combined = {}
    scores = {}
    for results in (vector_results, keyword_results):
        for rank, doc in enumerate(results, start=1):
            combined[doc.page_content] = doc
            scores[doc.page_content] = scores.get(doc.page_content, 0) + 1 / (60 + rank)
    return [combined[text] for text in sorted(scores, key=scores.get, reverse=True)]


@lru_cache(maxsize=1)
def _reranker():
    # Load this larger model only when optional reranking is enabled.
    from sentence_transformers import CrossEncoder
    return CrossEncoder("BAAI/bge-reranker-base")


def rerank_documents(question: str, documents: list, top_n: int = 3):
    if not documents:
        return []
    pairs = [[question, doc.page_content] for doc in documents]
    scores = _reranker().predict(pairs)
    ranked = sorted(zip(documents, scores), key=lambda item: item[1], reverse=True)
    return [{"document": doc, "score": float(score)} for doc, score in ranked[:top_n]]
