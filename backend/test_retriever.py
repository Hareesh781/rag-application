
from backend.services.retriever import (
    retrieve_documents,
    hybrid_search,
    rerank_documents
)

question = "What experience do I have building enterprise connectors?"

print("\n========== VECTOR SEARCH ==========")

vector_results = retrieve_documents(question, k=3)

for i, doc in enumerate(vector_results, 1):
    print(f"\nResult {i}:")
    print(doc.page_content[:300])


print("\n========== HYBRID SEARCH ==========")

hybrid_results = hybrid_search(question, k=3)

for i, doc in enumerate(hybrid_results, 1):
    print(f"\nResult {i}:")
    print(doc.page_content[:300])

print("\n========== RERANKED SEARCH ==========")

reranked_results = rerank_documents(
    question,
    hybrid_results,
    top_n=3
)

for i, result in enumerate(reranked_results, 1):
    print(f"\nResult {i}")
    print("Score:", result["score"])
    print(result["document"].page_content[:300])