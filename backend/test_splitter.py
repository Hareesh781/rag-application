
from backend.services.document_loader import load_pdf
from backend.services.text_splitter import split_documents

documents = load_pdf("backend/sample_data/Golla_Hareesh_resume_FDE.pdf")

chunks = split_documents(documents)

print("Total pages:", len(documents))
print("Total chunks:", len(chunks))

for i, chunk in enumerate(chunks[:3]):
    print(f"\nChunk {i + 1}:")
    print(chunk.page_content)
    print("Metadata:", chunk.metadata)
