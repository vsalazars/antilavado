from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import text as sa_text
from typing import Optional, Literal, List
from app.deps import get_db, require_cliente
from app.models import Usuario

DocType = Literal["norma","lineamiento","guia","manual","procedimiento"]

router = APIRouter(prefix="/cliente/buscar", tags=["Cliente-Buscar"])

@router.get("/")
def buscar(
    q: str = Query(..., min_length=2, description="Consulta en español"),
    tipo: Optional[DocType] = None,
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_cliente),
):
    # full text con ranking + fallback trigram
    # Nota: usamos la config 'es_unaccent' creada en SQL
    base_ft = """
        SELECT
          c.doc_id,
          c.tipo,
          c.pagina,
          c.texto,
          ts_rank_cd(c.ts, plainto_tsquery('es_unaccent', :q)) AS rank
        FROM documentos_chunks c
        WHERE c.ts @@ plainto_tsquery('es_unaccent', :q)
    """
    params = {"q": q}
    if tipo:
        base_ft += " AND c.tipo = :tipo"
        params["tipo"] = tipo
    base_ft += " ORDER BY rank DESC LIMIT :limit"
    params["limit"] = limit

    rows = db.execute(sa_text(base_ft), params).mappings().all()
    if rows:
        return {"mode": "fulltext", "count": len(rows), "items": rows}

    # fallback trigram (mejor cuando la consulta no está tokenizada)
    base_trgm = """
        SELECT
          c.doc_id,
          c.tipo,
          c.pagina,
          c.texto,
          similarity(c.texto, :q) AS sim
        FROM documentos_chunks c
        WHERE c.texto % :q
    """
    if tipo:
        base_trgm += " AND c.tipo = :tipo"
    base_trgm += " ORDER BY sim DESC LIMIT :limit"
    rows2 = db.execute(sa_text(base_trgm), params).mappings().all()
    return {"mode": "trigram", "count": len(rows2), "items": rows2}
