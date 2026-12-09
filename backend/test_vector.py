
from backend.services.document_loader import load_pdf
from backend.services.text_splitter import split_documents
from backend.services.vector_store import store_documents

documents = load_pdf("backend/sample_data/Golla_Hareesh_resume_FDE.pdf")

chunks = split_documents(documents)

db = store_documents(chunks)

print("Documents stored successfully!")

print("Total stored chunks:", db._collection.count())
