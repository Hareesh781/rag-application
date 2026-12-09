
from langchain_huggingface import HuggingFaceEmbeddings

embeddings = HuggingFaceEmbeddings(
    model_name="sentence-transformers/all-MiniLM-L6-v2"
)

def generate_embeddings(chunks):
    vectors = embeddings.embed_documents(
        [chunk.page_content for chunk in chunks]
    )

    return vectors
