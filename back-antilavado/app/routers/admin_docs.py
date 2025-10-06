import hashlib
import io
import os
import re
import unicodedata
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, status
from sqlalchemy.orm import Session
from pypdf import PdfReader

from app.core.config import settings
from app.deps import get_db, require_admin
from app.models import Documento, Usuario
from app.schemas import DocumentoOut, DocType

router = APIRouter(prefix="/admin/documentos", tags=["Admin-Documentos"])

ALLOWED_MIME = {"application/pdf"}
_slug_rx = re.compile(r"[^a-zA-Z0-9_-]+")


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = text.strip().lower()
    text = text.replace(" ", "-")
    text = _slug_rx.sub("-", text)
    text = re.sub(r"-{2,}", "-", text)
    return text.strip("-") or "doc"


def sha256_of_bytes(b: bytes) -> str:
    h = hashlib.sha256()
    h.update(b)
    return h.hexdigest()


def _pdf_date_to_iso(val: Optional[str]) -> Optional[str]:
    """
    Convierte fechas típicas PDF (p.ej. D:YYYYMMDDHHmmSS...) a ISO 8601.
    Si no puede parsear, regresa el valor original.
    """
    if not val:
        return None
    s = val
    if s.startswith("D:"):
        s = s[2:]

    # intentamos formatos decrecientes
    candidates = [
        ("%Y%m%d%H%M%S", 14),
        ("%Y%m%d%H%M", 12),
        ("%Y%m%d", 8),
    ]
    for fmt, ln in candidates:
        try:
            dt = datetime.strptime(s[:ln], fmt)
            return dt.isoformat()
        except Exception:
            continue
    return val


def _read_pdf_meta(pdf_bytes: bytes) -> tuple[Optional[int], dict]:
    """
    Lee número de páginas y metadatos embebidos del PDF.
    Nunca lanza excepción: si falla, regresa (None, {}).
    """
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        num_pages = len(reader.pages)
        info = reader.metadata or {}
        raw = {str(k).lstrip("/"): (str(v) if v is not None else None) for k, v in info.items()}

        meta = {
            "title": raw.get("Title"),
            "author": raw.get("Author"),
            "subject": raw.get("Subject"),
            "keywords": raw.get("Keywords"),
            "creator": raw.get("Creator"),
            "producer": raw.get("Producer"),
            "creation_date": _pdf_date_to_iso(raw.get("CreationDate")),
            "mod_date": _pdf_date_to_iso(raw.get("ModDate")),
            "raw": raw,
        }
        return num_pages, meta
    except Exception:
        return None, {}


@router.post("/upload", response_model=DocumentoOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    tipo: DocType = Form(..., description="Tipo: norma|lineamiento|guia|manual|procedimiento"),
    titulo: str = Form(..., description="Título legible"),
    descripcion: Optional[str] = Form(None),
    archivo: UploadFile = File(...),
    admin: Usuario = Depends(require_admin),
    db: Session = Depends(get_db),
):
    # Validar MIME declarado por el cliente
    mime = archivo.content_type or ""
    if mime not in ALLOWED_MIME:
        raise HTTPException(status_code=400, detail="Solo se permiten PDFs (application/pdf).")

    # Leer archivo en memoria con límite de tamaño
    data = await archivo.read()
    size = len(data)
    if size == 0:
        raise HTTPException(status_code=400, detail="Archivo vacío.")
    if size > settings.UPLOAD_MAX_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"Archivo excede el tamaño máximo permitido ({settings.UPLOAD_MAX_BYTES} bytes).",
        )

    # Detección de duplicado por hash
    digest = sha256_of_bytes(data)
    dup = db.query(Documento).filter(Documento.sha256 == digest).first()
    if dup:
        raise HTTPException(status_code=409, detail="Este archivo ya fue cargado (mismo contenido).")

    # Extraer metadatos del PDF (no crítico si falla)
    num_paginas, meta = _read_pdf_meta(data)

    # Preparar directorio de guardado
    base_dir = settings.UPLOAD_ROOT
    tipo_str = str(tipo)  # por compatibilidad con Enum/Literal
    tipo_dir = os.path.join(base_dir, tipo_str)
    os.makedirs(tipo_dir, exist_ok=True)

    # Construir nombre de archivo seguro (.pdf)
    original_name = (archivo.filename or "documento.pdf").strip()
    # ignoramos la extensión real y forzamos .pdf
    original_name_no_ext = os.path.splitext(original_name)[0]
    safe_base = slugify(f"{titulo}-{original_name_no_ext}")[:180]  # límite prudente
    filename = f"{safe_base}.pdf"

    # Evitar colisiones en el mismo directorio
    i = 1
    final_path = os.path.join(tipo_dir, filename)
    while os.path.exists(final_path):
        filename = f"{safe_base}-{i}.pdf"
        final_path = os.path.join(tipo_dir, filename)
        i += 1

    # Guardar en disco
    try:
        with open(final_path, "wb") as f:
            f.write(data)
    except Exception:
        raise HTTPException(status_code=500, detail="No fue posible guardar el archivo en disco.")

    # Persistir metadatos en BD
    rel_path = f"{tipo_str}/{filename}"
    doc = Documento(
        tipo=tipo,
        titulo=titulo,
        descripcion=descripcion,
        nombre_archivo=filename,
        ruta_relativa=rel_path,
        mime_type=mime,
        size_bytes=size,
        sha256=digest,
        subido_por=admin.id,
        num_paginas=num_paginas,
        meta_pdf=meta if meta else None,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    return doc


@router.get("/", response_model=List[DocumentoOut])
def list_documents(
    tipo: Optional[DocType] = None,
    q: Optional[str] = None,
    db: Session = Depends(get_db),
    admin: Usuario = Depends(require_admin),
):
    query = db.query(Documento)
    if tipo:
        query = query.filter(Documento.tipo == tipo)
    if q:
        like = f"%{q}%"
        query = query.filter(Documento.titulo.ilike(like))
    query = query.order_by(Documento.created_at.desc())
    return query.all()


# Evita 307 (pérdida de cookies) si llaman sin la barra final
@router.get("", response_model=List[DocumentoOut], include_in_schema=False)
def list_documents_no_slash(
    tipo: Optional[DocType] = None,
    q: Optional[str] = None,
    db: Session = Depends(get_db),
    admin: Usuario = Depends(require_admin),
):
    return list_documents(tipo=tipo, q=q, db=db, admin=admin)
