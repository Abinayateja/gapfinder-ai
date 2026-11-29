"""PDF/TXT text extraction, chunking with citation metadata, and storing a document."""
import re
import shutil
import time
from pathlib import Path

try:
    import pymupdf as fitz  # PyMuPDF (new import name)
except ImportError:  # pragma: no cover
    import fitz  # type: ignore

from database import UPLOAD_DIR, Chunk, Document

ALLOWED_EXT = {".pdf", ".txt", ".md"}
DOC_TYPES = {"syllabus", "study_material", "past_paper"}
CHUNK_SIZE = 700      # characters (assignment suggests 500-800)
CHUNK_OVERLAP = 100


# --------------------------------------------------------------------------- extraction
def extract_pages(path: Path):
    """Return [(page_number, text)]. TXT files use form-feeds as page breaks, else ~2500-char virtual pages."""
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        doc = fitz.open(str(path))
        pages = [(i + 1, doc[i].get_text("text").strip()) for i in range(len(doc))]
        doc.close()
        pages = [(n, t) for n, t in pages if t]
    else:
        raw = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        if "\f" in raw:
            parts = [p.strip("\n") for p in raw.split("\f")]
        else:
            parts, cur = [], ""
            for para in re.split(r"\n\s*\n", raw):
                if len(cur) + len(para) > 2500 and cur:
                    parts.append(cur)
                    cur = ""
                cur += para + "\n\n"
            if cur.strip():
                parts.append(cur)
        pages = [(i + 1, p) for i, p in enumerate(parts) if p.strip()]
    if not pages:
        raise ValueError("No readable text found in this file (scanned PDFs need OCR first).")
    return pages


# --------------------------------------------------------------------------- headings & chunking
_HEAD_NUM = re.compile(r"^(\d+(\.\d+)*[.)]?|[A-Z][.)]|[IVX]+[.)])\s+\S")
_HEAD_KW = re.compile(r"^(chapter|unit|module|section|topic|lesson|part)\b", re.I)
_SMALL = {"of", "and", "the", "in", "to", "for", "a", "an", "on", "vs", "with", "by"}


def is_heading(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 80 or s[-1] in ".,;?!":
        return False
    words = s.split()
    if s.startswith("#") or _HEAD_KW.match(s):
        return True
    if _HEAD_NUM.match(s) and len(words) <= 10:
        return True
    if s.isupper() and len(words) <= 10 and len(s) > 3:
        return True
    if len(words) <= 6 and sum(c.isalpha() for c in s) > 3:
        if all((w[0].isupper() or not w[0].isalpha() or w.lower() in _SMALL) for w in words):
            return True
    return False


def _windows(text: str, size: int, overlap: int):
    """Overlapping windows that prefer to end at a sentence boundary."""
    out, i = [], 0
    while i < len(text):
        end = min(i + size, len(text))
        if end < len(text):
            cut = max(text.rfind(". ", i + size - 200, end), text.rfind("? ", i + size - 200, end),
                      text.rfind("! ", i + size - 200, end))
            if cut > i + 200:
                end = cut + 1
        piece = text[i:end].strip()
        if piece:
            out.append(piece)
        if end >= len(text):
            break
        i = max(end - overlap, i + 1)
    return out


def _raw_windows(text: str, size: int = 800):
    """Non-overlapping windows that keep newlines (syllabus / past papers rely on line structure)."""
    out, i = [], 0
    while i < len(text):
        end = min(i + size, len(text))
        if end < len(text):
            nl = text.rfind("\n", i, end)
            if nl > i:
                end = nl + 1
        out.append(text[i:end])
        i = end
    return out


def chunk_pages(pages, filename: str, doc_type: str):
    """Return [{'text', 'metadata': {filename, doc_type, page, section_heading, idx}}]."""
    chunks, idx, heading = [], 0, ""
    for page_no, text in pages:
        if doc_type == "study_material":
            segs, buf, cur = [], [], heading
            for line in text.splitlines():
                s = line.strip()
                if not s:
                    continue
                if is_heading(s):
                    if buf:
                        segs.append([cur, " ".join(buf)])
                        buf = []
                    cur = s.lstrip("# ").strip()
                else:
                    buf.append(s)
            if buf:
                segs.append([cur, " ".join(buf)])
            heading = cur
            merged = []
            for h, t in segs:
                if merged and merged[-1][0] == h:
                    merged[-1][1] += " " + t
                else:
                    merged.append([h, t])
            pieces = [(h, w) for h, t in merged for w in _windows(t, CHUNK_SIZE, CHUNK_OVERLAP)]
        else:
            pieces = [("", w) for w in _raw_windows(text)]
        for h, w in pieces:
            if len(w.strip()) < 15:
                continue
            chunks.append({"text": w, "metadata": {"filename": filename, "doc_type": doc_type,
                                                   "page": page_no, "section_heading": h, "idx": idx}})
            idx += 1
    return chunks


# --------------------------------------------------------------------------- store + index
def ingest_document(db, user_id: int, filename: str, doc_type: str, data: bytes) -> Document:
    import rag_engine  # local import keeps module graph simple

    if doc_type not in DOC_TYPES:
        raise ValueError(f"doc_type must be one of {sorted(DOC_TYPES)}")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise ValueError("Only PDF, TXT or MD files are supported.")
    dest_dir = UPLOAD_DIR / str(user_id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)
    dest = dest_dir / f"{int(time.time() * 1000)}_{safe}"
    dest.write_bytes(data)
    try:
        pages = extract_pages(dest)
        chunks = chunk_pages(pages, Path(filename).name, doc_type)
        if not chunks:
            raise ValueError("The file has too little text to index.")
    except Exception:
        dest.unlink(missing_ok=True)
        raise

    doc = Document(user_id=user_id, filename=Path(filename).name, doc_type=doc_type, path=str(dest),
                   pages=len(pages), n_chunks=len(chunks))
    db.add(doc)
    db.flush()
    rows = []
    for c in chunks:
        m = c["metadata"]
        rows.append(Chunk(user_id=user_id, document_id=doc.id, doc_type=doc_type, filename=m["filename"],
                          page=m["page"], section=m["section_heading"], idx=m["idx"], text=c["text"]))
    db.add_all(rows)
    db.commit()
    rag_engine.index_chunks(user_id, rows)
    return doc


def remove_document(db, user_id: int, doc: Document):
    import rag_engine

    rag_engine.delete_document_vectors(user_id, doc.id)
    db.query(Chunk).filter(Chunk.document_id == doc.id).delete()
    Path(doc.path).unlink(missing_ok=True)
    db.delete(doc)
    db.commit()
