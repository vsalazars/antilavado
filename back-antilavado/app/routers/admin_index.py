# app/routers/admin_index.py
import io
import os
from datetime import datetime
from typing import Optional, List, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from pypdf import PdfReader

from app.core.config import settings
from app.deps import get_db, require_admin
from app.models import Documento, Usuario

router = APIRouter(prefix="/admin/indexar", tags=["Admin-Indexador"])


def _clean_text(s: Optional[str]) -> str:
    if not s:
        return ""
    s = " ".join(s.replace("\xa0", " ").split())
    return s.strip()


def _extract_pages_text(pdf_bytes: bytes) -> List[str]:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    out: List[str] = []
    for p in reader.pages:
        txt = p.extract_text() or ""
        out.append(_clean_text(txt))
    return out


def _insert_chunks(db: Session, doc: Documento, pages: List[str]) -> int:
    """Inserta un chunk por página en documentos_chunks y devuelve la cantidad creada."""
    params = []
    for i, page_text in enumerate(pages, start=1):
        if not page_text:
            continue
        params.append(
            {
                "doc_id": doc.id,
                "tipo": doc.tipo,
                "pagina": i,
                "start_char": 0,
                "end_char": len(page_text),
                "texto": page_text,
            }
        )
    if params:
        db.execute(
            text(
                """
                INSERT INTO documentos_chunks
                (doc_id, tipo, pagina, start_char, end_char, texto)
                VALUES
                (:doc_id, :tipo, :pagina, :start_char, :end_char, :texto)
                """
            ),
            params,
        )
    return len(params)


def _index_one(db: Session, doc: Documento) -> int:
    """Indexa un documento: borra chunks previos, extrae texto por página e inserta."""
    # Borrar chunks previos del documento (idempotente)
    db.execute(text("DELETE FROM documentos_chunks WHERE doc_id = :doc_id"), {"doc_id": doc.id})

    # Cargar PDF
    abs_path = os.path.join(settings.UPLOAD_ROOT, doc.ruta_relativa)
    if not os.path.isfile(abs_path):
        raise HTTPException(status_code=500, detail=f"Archivo no encontrado: {doc.ruta_relativa}")

    with open(abs_path, "rb") as f:
        pdf_bytes = f.read()

    pages = _extract_pages_text(pdf_bytes)
    created = _insert_chunks(db, doc, pages)

    # Marcar documento
    doc.indexado = True
    doc.indexado_at = datetime.utcnow()
    db.add(doc)

    return created


@router.post("/")
def indexar_pendientes(
    *,
    db: Session = Depends(get_db),
    admin: Usuario = Depends(require_admin),
    doc_id: Optional[int] = Query(None, description="Opcional: indexar solo este documento"),
) -> Dict[str, int]:
    """
    Indexa en documentos_chunks:
      - 1 fila por página (texto completo por página).
      - 'ts' (tsvector) se llena automáticamente (GENERATED ALWAYS).
    Marca documentos.indexado=true y documentos.indexado_at=now().
    """
    if doc_id is not None:
        doc = db.query(Documento).filter(Documento.id == doc_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Documento no encontrado")
        chunks_creados = _index_one(db, doc)
        db.commit()
        return {"procesados": 1, "chunks_creados": chunks_creados}

    docs: List[Documento] = (
        db.query(Documento)
        .filter(Documento.indexado.is_(False))
        .all()
    )
    if not docs:
        return {"procesados": 0, "chunks_creados": 0}

    total_chunks = 0
    for d in docs:
        total_chunks += _index_one(db, d)

    db.commit()
    return {"procesados": len(docs), "chunks_creados": total_chunks}


# Alias SIN slash para evitar 307 y pérdida de cookies
@router.post("", include_in_schema=False)
def indexar_pendientes_no_slash(
    *,
    db: Session = Depends(get_db),
    admin: Usuario = Depends(require_admin),
    doc_id: Optional[int] = Query(None),
) -> Dict[str, int]:
    return indexar_pendientes(db=db, admin=admin, doc_id=doc_id)


@router.post("/reindex")
def reindexar_todo(
    *,
    db: Session = Depends(get_db),
    admin: Usuario = Depends(require_admin),
) -> Dict[str, int]:
    """
    Reindexa TODOS los documentos (borra documentos_chunks y recrea).
    """
    docs: List[Documento] = db.query(Documento).all()
    if not docs:
        return {"procesados": 0, "chunks_creados": 0}

    db.execute(text("TRUNCATE TABLE documentos_chunks RESTART IDENTITY"))

    total_chunks = 0
    for d in docs:
        # Si el archivo no existe, lo salta
        abs_path = os.path.join(settings.UPLOAD_ROOT, d.ruta_relativa)
        if not os.path.isfile(abs_path):
            # También lo marcamos como no indexado para que quede claro
            d.indexado = False
            d.indexado_at = None
            db.add(d)
            continue

        total_chunks += _index_one(db, d)

    db.commit()
    return {"procesados": len(docs), "chunks_creados": total_chunks}


# Alias SIN slash para evitar 307 y pérdida de cookies
@router.post("/reindex", include_in_schema=False)
def reindexar_todo_no_slash(
    *,
    db: Session = Depends(get_db),
    admin: Usuario = Depends(require_admin),
) -> Dict[str, int]:
    return reindexar_todo(db=db, admin=admin)
