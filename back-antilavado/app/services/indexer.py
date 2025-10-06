from __future__ import annotations
from typing import Iterable, Optional
from pathlib import Path
from pypdf import PdfReader
from sqlalchemy.orm import Session
from app.models import Documento
from app.core.config import settings

# Chunking simple por longitud de caracteres
def _split_text(text: str, max_len: int = 1200, overlap: int = 150) -> Iterable[tuple[int,int,str]]:
    start = 0
    n = len(text)
    while start < n:
        end = min(start + max_len, n)
        # intenta cortar en salto de línea o espacio
        cut = text.rfind("\n", start, end)
        if cut == -1:
            cut = text.rfind(" ", start, end)
        if cut == -1 or cut <= start + 200:
            cut = end
        chunk = text[start:cut].strip()
        if chunk:
            yield (start, cut, chunk)
        if cut >= n: break
        start = max(0, cut - overlap)

def extract_pdf_text(file_path: Path) -> list[dict]:
    """
    Devuelve una lista por página: [{page, text}]
    """
    reader = PdfReader(str(file_path))
    out = []
    for i, page in enumerate(reader.pages):
        txt = page.extract_text() or ""
        out.append({"page": i+1, "text": txt})
    return out

def index_document(db: Session, doc: Documento) -> int:
    """
    Lee el PDF, genera chunks y los inserta en documentos_chunks.
    Retorna el número de chunks insertados.
    """
    from sqlalchemy import text as sa_text

    pdf_path = Path(settings.UPLOAD_ROOT) / doc.ruta_relativa  # p.ej. UPLOAD_ROOT/norma/archivo.pdf
    if not pdf_path.exists():
        raise FileNotFoundError(f"No existe el archivo: {pdf_path}")

    pages = extract_pdf_text(pdf_path)
    total = 0

    # Limpia chunks anteriores (por si reindexas)
    db.execute(sa_text("DELETE FROM documentos_chunks WHERE doc_id = :d"), {"d": doc.id})

    for p in pages:
        page_no = p["page"]
        txt = p["text"] or ""
        if not txt.strip():
            continue
        for start, end, chunk in _split_text(txt):
            db.execute(sa_text("""
                INSERT INTO documentos_chunks (doc_id, tipo, pagina, start_char, end_char, texto)
                VALUES (:doc_id, :tipo, :pagina, :start_char, :end_char, :texto)
            """), {
                "doc_id": doc.id,
                "tipo": doc.tipo,
                "pagina": page_no,
                "start_char": start,
                "end_char": end,
                "texto": chunk
            })
            total += 1

    db.execute(sa_text("""
        UPDATE documentos
        SET indexado = true, indexado_at = now()
        WHERE id = :doc_id
    """), {"doc_id": doc.id})

    db.commit()
    return total
