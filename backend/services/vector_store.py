from pathlib import Path

from langchain_chroma import Chroma
from backend.services.embedding import embeddings

vector_store = Chroma(
    collection_name="rag_documents",
    embedding_function=embeddings,
    persist_directory=str(Path(__file__).resolve().parents[1] / "chroma_db")
)

def store_documents(chunks):
    vector_store.add_documents(chunks)

    return vector_store
