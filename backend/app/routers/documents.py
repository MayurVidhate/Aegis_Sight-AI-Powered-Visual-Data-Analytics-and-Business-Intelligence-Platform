from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.deps import get_current_user
from app.models import (
    DocumentChunk,
    DocumentPage,
    ExtractedSafetyItem,
    SafetyDocument,
    SearchQueryLog,
    User,
)
from app.schemas import (
    DocumentOut,
    DocumentPageOut,
    DocumentPreviewOut,
    ExtractedItemOut,
    KnowledgeHitOut,
    KnowledgeSearchIn,
    KnowledgeSearchOut,
    KnowledgeStatisticsOut,
)
from app.services.documents import extract_pages, save_uploaded_document
from app.services.extractor import extract_safety_items
from app.services.knowledge import chunk_pages, perform_semantic_search
from app.services.vector_store import (
    delete_document_vectors,
    reconcile_document_vectors,
    sync_document_vectors,
)

logger = logging.getLogger("aegis_sight.documents")

router = APIRouter(prefix="/api", tags=["documents", "knowledge"])


def _doc_to_out(doc: SafetyDocument, is_duplicate: bool = False) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        original_filename=doc.original_filename,
        file_ext=doc.file_ext,
        content_type=doc.content_type,
        size_bytes=doc.size_bytes,
        status=doc.status,
        error_message=doc.error_message,
        page_count=doc.page_count,
        char_count=doc.char_count,
        needs_ocr=doc.needs_ocr,
        created_at=doc.created_at,
        processed_at=doc.processed_at,
        duplicate=is_duplicate,
    )


def process_document_pipeline(document_id: str, chroma_client: Any = None) -> None:
    """Synchronous or background worker that processes an uploaded document."""
    db = SessionLocal()
    try:
        doc = db.get(SafetyDocument, document_id)
        if not doc:
            return
        doc.status = "processing"
        db.commit()

        path = Path(doc.stored_path)
        if not path.is_file():
            raise FileNotFoundError(f"Source document file not found at {path}")

        # 1. Text extraction
        pages_text, needs_ocr = extract_pages(path, doc.file_ext)
        doc.needs_ocr = needs_ocr
        doc.page_count = len(pages_text)

        # Clear existing pages/chunks/extractions in case of reprocessing
        db.query(DocumentPage).filter(DocumentPage.document_id == doc.id).delete()
        db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
        db.query(ExtractedSafetyItem).filter(ExtractedSafetyItem.document_id == doc.id).delete()

        total_chars = 0
        for page_num, text in pages_text:
            total_chars += len(text)
            db.add(DocumentPage(document_id=doc.id, page_number=page_num, text=text))

        doc.char_count = total_chars

        # 2. Safety intelligence extraction
        extractions = extract_safety_items(pages_text)
        for item in extractions:
            db.add(
                ExtractedSafetyItem(
                    document_id=doc.id,
                    category=item.category,
                    content=item.content,
                    source_passage=item.source_passage,
                    page_number=item.page_number,
                    status="extracted",
                )
            )

        # 3. Text chunking for semantic retrieval
        chunks = chunk_pages(pages_text)
        chunk_dicts_for_vectors: list[dict[str, Any]] = []
        for chunk_idx, page_num, chunk_text in chunks:
            db.add(
                DocumentChunk(
                    document_id=doc.id,
                    chunk_index=chunk_idx,
                    page_number=page_num,
                    text=chunk_text,
                )
            )
            chunk_dicts_for_vectors.append(
                {
                    "document_id": doc.id,
                    "document_name": doc.original_filename,
                    "page_number": page_num,
                    "chunk_index": chunk_idx,
                    "text": chunk_text,
                }
            )

        # 4. Synchronize vector embeddings with ChromaDB
        if chunk_dicts_for_vectors:
            sync_document_vectors(doc.id, chunk_dicts_for_vectors, client=chroma_client)

        doc.status = "processed"
        doc.processed_at = datetime.now(timezone.utc)
        doc.error_message = None
        db.commit()
    except Exception as exc:  # noqa: BLE001
        logger.error("Document pipeline processing failed for %s: %s", document_id, exc)
        db.rollback()
        # Clean up any partial vectors for this document
        try:
            delete_document_vectors(document_id, client=chroma_client)
        except Exception as cleanup_exc:
            logger.warning("Failed to clean up vectors after processing error: %s", cleanup_exc)

        # Clear any leftover SQLite chunks/pages/extractions for the failed document
        try:
            db.query(DocumentPage).filter(DocumentPage.document_id == document_id).delete()
            db.query(DocumentChunk).filter(DocumentChunk.document_id == document_id).delete()
            db.query(ExtractedSafetyItem).filter(ExtractedSafetyItem.document_id == document_id).delete()
        except Exception as cleanup_db_exc:
            logger.warning("Failed to clean up DB chunks after processing error: %s", cleanup_db_exc)

        doc = db.get(SafetyDocument, document_id)
        if doc:
            doc.status = "failed"
            doc.error_message = str(exc)
            doc.processed_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()


@router.post("/documents/upload", response_model=list[DocumentOut], status_code=status.HTTP_201_CREATED)
def upload_documents(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    results: list[DocumentOut] = []

    for file in files:
        doc_id, dest, original_name, ext, size_bytes, sha = save_uploaded_document(file)

        # Check for existing document with same hash for this user
        existing = (
            db.query(SafetyDocument)
            .filter(SafetyDocument.owner_id == current_user.id, SafetyDocument.sha256 == sha)
            .first()
        )
        if existing and existing.status == "processed":
            # Remove redundant duplicate file from disk
            dest.unlink(missing_ok=True)
            results.append(_doc_to_out(existing, is_duplicate=True))
            continue

        doc = SafetyDocument(
            id=doc_id,
            owner_id=current_user.id,
            original_filename=original_name,
            stored_path=str(dest),
            content_type=file.content_type or "application/octet-stream",
            file_ext=ext,
            sha256=sha,
            size_bytes=size_bytes,
            status="uploaded",
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

        # Execute document processing
        background_tasks.add_task(process_document_pipeline, doc.id)
        results.append(_doc_to_out(doc))

    return results


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(SafetyDocument).filter(SafetyDocument.owner_id == current_user.id)
    if status_filter:
        q = q.filter(SafetyDocument.status == status_filter)
    docs = q.order_by(SafetyDocument.created_at.desc()).all()
    return [_doc_to_out(d) for d in docs]


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.get(SafetyDocument, document_id)
    if not doc or doc.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return _doc_to_out(doc)


@router.get("/documents/{document_id}/preview", response_model=DocumentPreviewOut)
def get_document_preview(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.get(SafetyDocument, document_id)
    if not doc or doc.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    pages = (
        db.query(DocumentPage)
        .filter(DocumentPage.document_id == doc.id)
        .order_by(DocumentPage.page_number.asc())
        .all()
    )
    return DocumentPreviewOut(
        document=_doc_to_out(doc),
        pages=[DocumentPageOut(page_number=p.page_number, text=p.text) for p in pages],
    )


@router.get("/documents/{document_id}/extractions", response_model=list[ExtractedItemOut])
def get_document_extractions(
    document_id: str,
    category: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.get(SafetyDocument, document_id)
    if not doc or doc.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    q = db.query(ExtractedSafetyItem).filter(ExtractedSafetyItem.document_id == doc.id)
    if category:
        q = q.filter(ExtractedSafetyItem.category == category)
    items = q.order_by(ExtractedSafetyItem.page_number.asc()).all()

    return [
        ExtractedItemOut(
            id=item.id,
            document_id=item.document_id,
            document_name=doc.original_filename,
            category=item.category,
            content=item.content,
            source_passage=item.source_passage,
            page_number=item.page_number,
            created_at=item.created_at,
            status=item.status,
        )
        for item in items
    ]


@router.delete("/documents/{document_id}")
def delete_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.get(SafetyDocument, document_id)
    if not doc or doc.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    # 1. Staged deletion state: SQLite retains document record and marks pending deletion
    doc.status = "pending_deletion"
    doc.error_message = None
    db.commit()
    db.refresh(doc)

    # 2. Vector store cleanup: Remove associated ChromaDB vectors with verification
    try:
        delete_document_vectors(doc.id)
    except Exception as exc:
        logger.error("Could not delete Chroma vectors for document %s: %s", doc.id, exc)
        try:
            doc.status = "deletion_failed"
            doc.error_message = f"Vector cleanup failed: {exc}"
            db.commit()
        except Exception:
            db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete document vectors from vector store: {exc}",
        )

    # 3. Physical file deletion: Remove stored file safely (handle missing files gracefully)
    if doc.stored_path:
        path = Path(doc.stored_path)
        if path.exists():
            path.unlink(missing_ok=True)

    # 4. Database deletion: Remove SQLite document record
    try:
        db.delete(doc)
        db.commit()
    except Exception as exc:
        logger.error("Failed to delete SQLite record for document %s: %s", doc.id, exc)
        db.rollback()
        try:
            doc_retry = db.get(SafetyDocument, document_id)
            if doc_retry:
                doc_retry.status = "deletion_failed"
                doc_retry.error_message = f"Database record deletion failed: {exc}"
                db.commit()
        except Exception:
            db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete document record from database: {exc}",
        )

    return {"status": "deleted", "id": document_id}


@router.post("/documents/{document_id}/reconcile")
def reconcile_document_endpoint(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.get(SafetyDocument, document_id)
    if doc and doc.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    return reconcile_document_vectors(document_id, db=db, auto_cleanup=True)


@router.post("/documents/{document_id}/reprocess", response_model=DocumentOut)
def reprocess_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.get(SafetyDocument, document_id)
    if not doc or doc.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    doc.status = "uploaded"
    doc.error_message = None
    db.commit()

    background_tasks.add_task(process_document_pipeline, doc.id)
    return _doc_to_out(doc)


@router.post("/knowledge/search", response_model=KnowledgeSearchOut)
def search_knowledge_base(
    payload: KnowledgeSearchIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Fetch all chunks owned by this user
    rows = (
        db.query(DocumentChunk, SafetyDocument.original_filename)
        .join(SafetyDocument, DocumentChunk.document_id == SafetyDocument.id)
        .filter(SafetyDocument.owner_id == current_user.id, SafetyDocument.status == "processed")
        .all()
    )

    chunk_dicts = [
        {
            "document_id": chunk.document_id,
            "document_name": doc_name,
            "page_number": chunk.page_number,
            "chunk_index": chunk.chunk_index,
            "text": chunk.text,
        }
        for chunk, doc_name in rows
    ]

    result = perform_semantic_search(payload.query, chunk_dicts, limit=payload.limit)

    # Log query
    db.add(SearchQueryLog(user_id=current_user.id, query=payload.query.strip(), result_count=len(result.hits)))
    db.commit()

    return KnowledgeSearchOut(
        query=result.query,
        answer=result.answer,
        results=[
            KnowledgeHitOut(
                document_id=h.document_id,
                document_name=h.document_name,
                page_number=h.page_number,
                passage=h.passage,
                score=h.score,
            )
            for h in result.hits
        ],
    )


@router.get("/knowledge/extractions", response_model=list[ExtractedItemOut])
def list_knowledge_extractions(
    category: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(ExtractedSafetyItem, SafetyDocument.original_filename)
        .join(SafetyDocument, ExtractedSafetyItem.document_id == SafetyDocument.id)
        .filter(SafetyDocument.owner_id == current_user.id)
    )
    if category:
        q = q.filter(ExtractedSafetyItem.category == category)
    items = q.order_by(ExtractedSafetyItem.created_at.desc()).limit(100).all()

    return [
        ExtractedItemOut(
            id=item.id,
            document_id=item.document_id,
            document_name=doc_name,
            category=item.category,
            content=item.content,
            source_passage=item.source_passage,
            page_number=item.page_number,
            created_at=item.created_at,
            status=item.status,
        )
        for item, doc_name in items
    ]


@router.get("/knowledge/stats", response_model=KnowledgeStatisticsOut)
def get_knowledge_statistics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs_q = db.query(SafetyDocument).filter(SafetyDocument.owner_id == current_user.id)
    total_docs = docs_q.count()
    processed_docs = docs_q.filter(SafetyDocument.status == "processed").count()
    processing_docs = docs_q.filter(SafetyDocument.status.in_(["uploaded", "processing", "pending_deletion"])).count()
    failed_docs = docs_q.filter(SafetyDocument.status.in_(["failed", "deletion_failed"])).count()

    chunks_count = (
        db.query(DocumentChunk)
        .join(SafetyDocument, DocumentChunk.document_id == SafetyDocument.id)
        .filter(SafetyDocument.owner_id == current_user.id)
        .count()
    )

    extractions_count = (
        db.query(ExtractedSafetyItem)
        .join(SafetyDocument, ExtractedSafetyItem.document_id == SafetyDocument.id)
        .filter(SafetyDocument.owner_id == current_user.id)
        .count()
    )

    queries_count = (
        db.query(SearchQueryLog)
        .filter(SearchQueryLog.user_id == current_user.id)
        .count()
    )

    return KnowledgeStatisticsOut(
        total_documents=total_docs,
        processed_documents=processed_docs,
        processing_documents=processing_docs,
        failed_documents=failed_docs,
        chunk_count=chunks_count,
        extraction_count=extractions_count,
        search_queries=queries_count,
    )
