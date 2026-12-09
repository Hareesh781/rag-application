"""Small local PDF catalog; keep indexed chunks in the existing Chroma collection."""
import hashlib
import json
from pathlib import Path
import sys
from threading import RLock
from uuid import uuid4

BACKEND = Path(__file__).resolve().parents[1]
DATA_DIR = BACKEND / "data"
CATALOG_PATH = DATA_DIR / "documents.json"
UPLOAD_DIR = DATA_DIR / "uploads"
SAMPLE_PATH = BACKEND / "sample_data" / "Golla_Hareesh_resume_FDE.pdf"
MAX_FILE_SIZE = 10 * 1024 * 1024
document_lock = RLock()
_revision = 0


def _load_catalog():
    if CATALOG_PATH.exists():
        return json.loads(CATALOG_PATH.read_text())
    # Keep the user's original document and legacy vector index available.
    if SAMPLE_PATH.exists():
        return {"sample": {
            "id": "sample", "name": SAMPLE_PATH.name, "path": str(SAMPLE_PATH),
            "status": "available", "legacy_sources": [
                "backend/sample_data/Golla_Hareesh_resume_FDE.pdf", str(SAMPLE_PATH),
            ],
        }}
    return {}


def _save_catalog(catalog):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temporary = DATA_DIR / f"documents-{uuid4().hex}.tmp"
    try:
        temporary.write_text(json.dumps(catalog, indent=2))
        temporary.replace(CATALOG_PATH)
    finally:
        temporary.unlink(missing_ok=True)


def _changed():
    global _revision
    _revision += 1
    retriever = sys.modules.get("backend.services.retriever")
    if retriever is not None:
        retriever.clear_retriever_cache()


def get_revision():
    return _revision


def list_documents():
    with document_lock:
        return [{key: item[key] for key in ("id", "name", "status", "chunks") if key in item}
                for item in _load_catalog().values()]


def get_search_filter():
    catalog = _load_catalog()
    if not catalog:
        return None
    filters = [{"document_id": {"$in": list(catalog)}}]
    sources = [source for item in catalog.values() for source in item.get("legacy_sources", [])]
    if sources:
        filters.append({"source": {"$in": sources}})
    return filters[0] if len(filters) == 1 else {"$or": filters}


def _document_filter(item):
    filters = [{"document_id": item["id"]}]
    if item.get("legacy_sources"):
        filters.append({"source": {"$in": item["legacy_sources"]}})
    return filters[0] if len(filters) == 1 else {"$or": filters}


def _index_pdf(item):
    from backend.services.document_loader import load_pdf
    from backend.services.text_splitter import split_documents
    from backend.services.vector_store import vector_store

    chunks = [chunk for chunk in split_documents(load_pdf(item["path"])) if chunk.page_content.strip()]
    if not chunks:
        raise ValueError("This PDF contains no readable text. Scanned PDFs need OCR first.")
    for chunk in chunks:
        chunk.metadata.update({"document_id": item["id"], "source": item["name"]})
    ids = [f'{item["id"]}:{index}' for index in range(len(chunks))]
    try:
        vector_store.add_documents(chunks, ids=ids)
    except Exception:
        vector_store.delete(ids=ids)
        raise
    return len(chunks)


def ensure_documents_indexed():
    with document_lock:
        catalog = _load_catalog()
        for item in catalog.values():
            if item["status"] == "ready":
                continue
            from backend.services.vector_store import vector_store
            existing = vector_store.get(where=_document_filter(item), include=["metadatas"])
            item["chunks"] = len(existing["ids"]) or _index_pdf(item)
            item["status"] = "ready"
            _save_catalog(catalog)
            _changed()


def add_document(filename, content):
    name = Path((filename or "").replace("\\", "/")).name
    if not name.lower().endswith(".pdf") or not content.startswith(b"%PDF-"):
        raise ValueError("Please upload a PDF file.")
    if len(content) > MAX_FILE_SIZE:
        raise ValueError("Please upload a PDF smaller than 10 MB.")
    document_id = hashlib.sha256(content).hexdigest()
    with document_lock:
        catalog = _load_catalog()
        if document_id in catalog:
            return next(item for item in list_documents() if item["id"] == document_id)
        # The original sample predates content-hash IDs; deduplicate it too.
        for existing in catalog.values():
            try:
                if hashlib.sha256(Path(existing["path"]).read_bytes()).hexdigest() == document_id:
                    return next(item for item in list_documents() if item["id"] == existing["id"])
            except OSError:
                continue
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        path = UPLOAD_DIR / f"{document_id}.pdf"
        item = {"id": document_id, "name": name[:200], "path": str(path), "status": "ready"}
        try:
            path.write_bytes(content)
            item["chunks"] = _index_pdf(item)
            catalog[document_id] = item
            _save_catalog(catalog)
        except Exception:
            try:
                from backend.services.vector_store import vector_store
                indexed = vector_store.get(where={"document_id": document_id}, include=["metadatas"])
                if indexed["ids"]:
                    vector_store.delete(ids=indexed["ids"])
            except Exception:
                # A missing embedding model must not prevent file cleanup.
                pass
            finally:
                path.unlink(missing_ok=True)
            raise
        _changed()
        return next(item for item in list_documents() if item["id"] == document_id)


def remove_document(document_id):
    with document_lock:
        catalog = _load_catalog()
        if document_id not in catalog:
            raise KeyError(document_id)
        item = catalog[document_id]
        from backend.services.vector_store import vector_store
        indexed = vector_store.get(where=_document_filter(item), include=["metadatas"])
        if indexed["ids"]:
            try:
                vector_store.delete(ids=indexed["ids"])
            finally:
                _changed()
        # Keep the catalog entry if file deletion fails, so removal can be retried.
        # Never physically delete the user's original sample PDF.
        path = Path(item["path"])
        if path.parent == UPLOAD_DIR:
            path.unlink(missing_ok=True)
        del catalog[document_id]
        _save_catalog(catalog)
        _changed()
