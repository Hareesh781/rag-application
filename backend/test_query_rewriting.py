
from backend.services.llm import rewrite_query

question = "What did I build for employee support?"

rewritten_queries = rewrite_query(question)

print("\nOriginal Question:")
print(question)

print("\nRewritten Queries:")

for i, query in enumerate(rewritten_queries, 1):
    print(f"{i}. {query}")
