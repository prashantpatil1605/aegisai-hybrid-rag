# from datetime import datetime, timezone
# from pathlib import Path
# import fitz  # PyMuPDF


# def extract_pages(file_path: str | Path, file_name: str | None = None) -> list[dict]:
#     """Extract text page-by-page so every chunk preserves exact page citations."""
#     path = Path(file_path)
#     if not path.exists():
#         raise FileNotFoundError(f"File not found: {path}")

#     source_name = file_name or path.name
#     ext = path.suffix.lower()
#     pages: list[dict] = []

#     if ext == ".pdf":
#         with fitz.open(path) as doc:
#             for page_index, page in enumerate(doc, start=1):
#                 text = " ".join(page.get_text("text").split())
#                 if text:
#                     pages.append(
#                         {
#                             "file_name": source_name,
#                             "page_number": page_index,
#                             "content": text,
#                         }
#                     )
#     elif ext in {".txt", ".md"}:
#         raw_text = path.read_text(encoding="utf-8", errors="ignore")
#         cleaned = " ".join(raw_text.split())
#         if cleaned:
#             pages.append(
#                 {
#                     "file_name": source_name,
#                     "page_number": 1,
#                     "content": cleaned,
#                 }
#             )
#     else:
#         raise ValueError(f"Unsupported file format: {ext}. Use PDF, TXT, or MD.")

#     return pages


# def chunk_text(
#     text: str,
#     chunk_size: int = 700,
#     overlap: int = 120,
# ) -> list[str]:
#     """Split text into overlapping word chunks while keeping sentence boundaries clean."""
#     if overlap >= chunk_size:
#         raise ValueError("overlap must be smaller than chunk_size")

#     words = text.split()
#     if not words:
#         return []

#     chunks: list[str] = []
#     step = chunk_size - overlap
#     for start in range(0, len(words), step):
#         part = words[start : start + chunk_size]
#         if not part:
#             break
#         chunks.append(" ".join(part))
#         if start + chunk_size >= len(words):
#             break

#     return chunks


# def build_document_records(
#     file_path: str | Path,
#     file_name: str | None = None,
#     chunk_size: int = 700,
#     overlap: int = 120,
# ) -> list[dict]:
#     """Turn a document into structured chunk records ready for embedding & Supabase insert."""
#     pages = extract_pages(file_path=file_path, file_name=file_name)
#     records: list[dict] = []
#     now_iso = datetime.now(timezone.utc).isoformat()

#     for page in pages:
#         page_chunks = chunk_text(
#             text=page["content"],
#             chunk_size=chunk_size,
#             overlap=overlap,
#         )
#         for idx, chunk in enumerate(page_chunks):
#             records.append(
#                 {
#                     "file_name": page["file_name"],
#                     "page_number": page["page_number"],
#                     "chunk_index": idx,
#                     "content": chunk,
#                     "created_at": now_iso,
#                 }
#             )

#     return records









from datetime import datetime, timezone
from pathlib import Path
import re
import fitz  # PyMuPDF


def _clean_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def extract_pages(file_path: str | Path, file_name: str | None = None) -> list[dict]:
    """Extract text page-by-page so every chunk preserves exact page citations."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    source_name = (file_name or path.name).strip()
    ext = path.suffix.lower()
    pages: list[dict] = []

    if ext == ".pdf":
        with fitz.open(path) as doc:
            for page_index, page in enumerate(doc, start=1):
                text = _clean_whitespace(page.get_text("text"))
                if text:
                    pages.append(
                        {
                            "file_name": source_name,
                            "page_number": page_index,
                            "content": text,
                        }
                    )
    elif ext in {".txt", ".md"}:
        raw_text = path.read_text(encoding="utf-8", errors="ignore")
        cleaned = _clean_whitespace(raw_text)
        if cleaned:
            pages.append(
                {
                    "file_name": source_name,
                    "page_number": 1,
                    "content": cleaned,
                }
            )
    else:
        raise ValueError(f"Unsupported file format: {ext}. Use PDF, TXT, or MD.")

    return pages


def chunk_text(
    text: str,
    chunk_size: int = 400,
    overlap: int = 60,
) -> list[str]:
    """Split text into overlapping word chunks with safe bounds."""
    words = _clean_whitespace(text).split()
    if not words:
        return []

    safe_size = max(80, min(int(chunk_size or 400), 600))
    safe_overlap = max(0, min(int(overlap or 0), safe_size // 3))
    step = max(1, safe_size - safe_overlap)

    chunks: list[str] = []
    for start in range(0, len(words), step):
        part = words[start : start + safe_size]
        if not part:
            break
        chunks.append(" ".join(part))
        if start + safe_size >= len(words):
            break

    return chunks


def build_document_records(
    file_path: str | Path,
    file_name: str | None = None,
    chunk_size: int = 400,
    overlap: int = 60,
) -> list[dict]:
    """Turn a document into structured chunk records ready for embedding & Supabase insert."""
    pages = extract_pages(file_path=file_path, file_name=file_name)
    records: list[dict] = []
    now_iso = datetime.now(timezone.utc).isoformat()
    running_index = 0

    for page in pages:
        page_chunks = chunk_text(
            text=page["content"],
            chunk_size=chunk_size,
            overlap=overlap,
        )
        for chunk in page_chunks:
            records.append(
                {
                    "file_name": page["file_name"],
                    "page_number": page["page_number"],
                    "chunk_index": running_index,
                    "content": chunk,
                    "created_at": now_iso,
                }
            )
            running_index += 1

    return records