from backend.services.document_loader import load_pdf

documents = load_pdf("backend/sample_data/Golla_Hareesh_resume_FDE.pdf")

print(documents)

for doc in documents[:2]:
    print("\nPage content:")
    print(doc.page_content[:500])

    print("\nMetadata:")
    print(doc.metadata)