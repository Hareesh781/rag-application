import os

from backend.services.retriever import hybrid_search, rerank_documents
from backend.services.llm import generate_answer, rewrite_query


def ask_question(question: str, mode: str = "documents"):
    # Simple questions use one search, not a model call plus three searches.
    if os.getenv("RAG_QUERY_REWRITING", "false").lower() == "true":
        queries = rewrite_query(question) or [question]
    else:
        queries = [question]

    documents = {}
    for query in dict.fromkeys(queries):
        for doc in hybrid_search(query, k=4):
            documents[doc.page_content] = doc
    documents = list(documents.values())

    if not documents:
        if mode == "documents":
            return "From your documents: I couldn't find indexed document content. Please upload a readable PDF first."
        return generate_answer(question, "", mode=mode)

    if os.getenv("RAG_RERANKING", "false").lower() == "true":
        ranked = rerank_documents(question, documents, top_n=3)
        documents = [result["document"] for result in ranked]
    else:
        documents = documents[:3]

    context = "\n\n".join(doc.page_content for doc in documents)
    return generate_answer(question, context, mode=mode)
