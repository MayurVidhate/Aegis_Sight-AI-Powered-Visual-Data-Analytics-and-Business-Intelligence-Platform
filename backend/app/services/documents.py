from __future__ import annotations

import csv
import hashlib
import io
import shutil
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.config import DOCUMENTS_DIR, settings

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".csv"}


def compute_sha256(file_path: Path) -> str:
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def save_uploaded_document(
    file: UploadFile,
    max_mb: int | None = None,
    organization_id: int | None = None,
) -> tuple[str, Path, str, str, int, str]:
    """
    Saves an uploaded document safely to an organization-isolated subdirectory under DOCUMENTS_DIR.
    Returns (doc_id, stored_path, original_filename, file_ext, size_bytes, sha256).
    """
    original = Path(file.filename or "document.txt").name
    ext = Path(original).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported document format '{ext}'. Allowed: PDF, DOCX, TXT, CSV.",
        )

    doc_id = str(uuid.uuid4())
    safe_filename = f"{doc_id}{ext}"
    if organization_id is not None:
        target_dir = DOCUMENTS_DIR / f"org_{int(organization_id)}"
    else:
        target_dir = DOCUMENTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    dest = (target_dir / safe_filename).resolve()
    if not dest.is_relative_to(target_dir.resolve()):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename.")

    limit_bytes = (max_mb or settings.max_document_mb) * 1024 * 1024
    hasher = hashlib.sha256()
    size = 0

    try:
        with dest.open("wb") as out:
            while chunk := file.file.read(65536):
                size += len(chunk)
                if size > limit_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Document exceeds maximum permitted size of {max_mb or settings.max_document_mb}MB.",
                    )
                hasher.update(chunk)
                out.write(chunk)
    except Exception:
        if dest.exists():
            dest.unlink(missing_ok=True)
        raise

    if size == 0:
        if dest.exists():
            dest.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    return doc_id, dest, original, ext, size, hasher.hexdigest()


def extract_pages(path: Path, ext: str) -> tuple[list[tuple[int, str]], bool]:
    """
    Extracts text per page or row.
    Returns a list of (page_or_row_number, text) and a boolean needs_ocr flag.
    """
    ext = ext.lower()
    if ext == ".pdf":
        return _extract_pdf(path)
    elif ext == ".docx":
        return _extract_docx(path)
    elif ext == ".csv":
        return _extract_csv(path)
    elif ext == ".txt":
        return _extract_txt(path)
    else:
        raise ValueError(f"Unsupported extension {ext}")


def _extract_pdf(path: Path) -> tuple[list[tuple[int, str]], bool]:
    from pypdf import PdfReader

    pages_text: list[tuple[int, str]] = []
    needs_ocr = False

    try:
        reader = PdfReader(str(path))
        total_chars = 0
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            total_chars += len(text)
            pages_text.append((idx, text))

        if len(pages_text) == 0:
            needs_ocr = True
        elif total_chars < 15 * len(pages_text):
            # Scanned PDF or raster image without text layer
            needs_ocr = True
    except Exception as exc:
        raise RuntimeError(f"Failed to parse PDF document: {exc}") from exc

    return pages_text, needs_ocr


def _extract_docx(path: Path) -> tuple[list[tuple[int, str]], bool]:
    import docx

    pages_text: list[tuple[int, str]] = []
    try:
        doc = docx.Document(str(path))
        # Group paragraphs into virtual pages (~400 words per page)
        current_page = 1
        current_words = 0
        current_paragraphs: list[str] = []

        for p in doc.paragraphs:
            text = p.text.strip()
            if not text:
                continue
            words = len(text.split())
            if current_words + words > 400 and current_paragraphs:
                pages_text.append((current_page, "\n".join(current_paragraphs)))
                current_page += 1
                current_paragraphs = [text]
                current_words = words
            else:
                current_paragraphs.append(text)
                current_words += words

        # Also extract text from tables
        table_lines: list[str] = []
        for table in doc.tables:
            for row in table.rows:
                row_vals = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_vals:
                    table_lines.append(" | ".join(row_vals))

        if table_lines:
            current_paragraphs.append("\nTable Data:\n" + "\n".join(table_lines))

        if current_paragraphs:
            pages_text.append((current_page, "\n".join(current_paragraphs)))

        if not pages_text:
            pages_text.append((1, ""))
    except Exception as exc:
        raise RuntimeError(f"Failed to parse DOCX document: {exc}") from exc

    return pages_text, False


def _extract_csv(path: Path) -> tuple[list[tuple[int, str]], bool]:
    pages_text: list[tuple[int, str]] = []
    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            reader = csv.reader(f)
            header = None
            row_idx = 1
            for row in reader:
                if not row or all(not cell.strip() for cell in row):
                    row_idx += 1
                    continue
                if header is None:
                    header = [h.strip() for h in row]
                    row_idx += 1
                    continue

                formatted_parts = []
                for i, val in enumerate(row):
                    clean_val = val.strip()
                    if not clean_val:
                        continue
                    col_name = header[i] if i < len(header) and header[i] else f"Column {i+1}"
                    formatted_parts.append(f"{col_name}: {clean_val}")

                if formatted_parts:
                    line = f"Row {row_idx}: " + ", ".join(formatted_parts)
                    pages_text.append((row_idx, line))
                row_idx += 1

        if not pages_text:
            pages_text.append((1, ""))
    except Exception as exc:
        raise RuntimeError(f"Failed to parse CSV file: {exc}") from exc

    return pages_text, False


def _extract_txt(path: Path) -> tuple[list[tuple[int, str]], bool]:
    pages_text: list[tuple[int, str]] = []
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
        lines = [line.rstrip() for line in content.splitlines()]
        chunk_lines = 40  # virtual page length
        page_num = 1
        for i in range(0, max(len(lines), 1), chunk_lines):
            page_content = "\n".join(lines[i : i + chunk_lines]).strip()
            pages_text.append((page_num, page_content))
            page_num += 1
        if not pages_text:
            pages_text.append((1, ""))
    except Exception as exc:
        raise RuntimeError(f"Failed to read text file: {exc}") from exc

    return pages_text, False
