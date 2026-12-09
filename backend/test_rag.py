
from backend.services.rag_pipeline import ask_question

question = "Explain my Ess project?"

answer = ask_question(question)

print("\nUser Question:")
print(question)

print("\nRAG Answer:")
print(answer)
