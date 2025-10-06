# app/routers/cliente_docs.py
from typing import List, Optional
import os

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.deps import get_db, require_cliente_or_admin
from app.models import Documento, Usuario
from app.schemas import DocumentoOut, DocType
from app.core.config import settings

router = APIRouter(prefix="/cliente", tags=["Cliente"])

@router.get("/documentos", response_model=List[DocumentoOut])
def list_documentos_cliente(
    tipo: Optional[DocType] = None,
    q: Optional[str] = None,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_cliente_or_admin),
):
    """
    Lista documentos accesibles al cliente (por ahora, todos).
    Filtros:
      - tipo: norma|lineamiento|guia|manual|procedimiento
      - q: texto en título (ILIKE)
    """
    query = db.query(Documento)
    if tipo:
        query = query.filter(Documento.tipo == tipo)
    if q:
        query = query.filter(Documento.titulo.ilike(f"%{q}%"))
    query = query.order_by(Documento.created_at.desc())
    return query.all()

# --------- OPCIONAL: descarga protegida (con sesión) -------------
@router.get("/archivo")
def descargar_archivo_protegido(
    tipo: DocType,
    filename: str,
    user: Usuario = Depends(require_cliente_or_admin),
):
    """
    Descarga protegida con verificación de sesión/rol.
    Úsala si NO quieres exponer los archivos como estáticos públicos.
    Front: GET /api/cliente/archivo?tipo=norma&filename=mi-archivo.pdf
    """
    base = settings.UPLOAD_ROOT
    safe_filename = os.path.basename(filename)  # evita path traversal
    full_path = os.path.join(base, tipo, safe_filename)

    if not os.path.isfile(full_path):
        raise HTTPException(status_code=404, detail="Archivo no encontrado")

    return FileResponse(
        full_path,
        media_type="application/pdf",
        filename=safe_filename,
    )
