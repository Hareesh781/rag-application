
from backend.services.llm import generate_answer

question = "What is Python?"

context = """
Python is a high-level programming language.
It is widely used for backend development,
automation, data science and artificial intelligence.
"""

answer = generate_answer(question, context)

print("\nGemini Answer:")
print(answer)
