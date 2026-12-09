
from backend.services.document_loader import load_pdf
from backend.services.text_splitter import split_documents
from backend.services.embedding import generate_embeddings

documents = load_pdf("backend/sample_data/Golla_Hareesh_resume_FDE.pdf")

chunks = split_documents(documents)

vectors = generate_embeddings(chunks)

print("Total chunks:", len(chunks))
print("Total vectors:", len(vectors))

print("\nFirst vector:")
print(vectors[0])

print("\nVector dimensions:")
print(len(vectors[0]))
