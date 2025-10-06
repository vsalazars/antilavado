# app/routers/cliente_search.py
from typing import Optional, Dict, Any, List
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.deps import get_db, require_cliente
from app.models import DocType

router = APIRouter(prefix="/cliente/buscar", tags=["Cliente-Buscar"])

def _clamp(n: int, lo: int, hi: int) -> int:
    return max(lo, min(n, hi))

def _validate_tipo(tipo: Optional[str]) -> Optional[str]:
    if not tipo:
        return None
    try:
        DocType(tipo)  # valida contra enum
        return tipo
    except Exception:
        raise HTTPException(status_code=400, detail="tipo inválido")

_SQL_BASE = """
WITH q AS (SELECT plainto_tsquery('es_unaccent', :q) AS tsq)
SELECT
  c.id                 AS chunk_id,
  d.id                 AS doc_id,
  c.pagina             AS pagina,
  d.titulo             AS titulo,
  d.tipo               AS tipo,
  d.nombre_archivo     AS nombre_archivo,
  d.ruta_relativa      AS ruta_relativa,
  d.size_bytes         AS size_bytes,
  d.num_paginas        AS num_paginas,
  ts_rank(c.ts, q.tsq) AS score,
  ts_headline(
    'es_unaccent',
    c.texto,
    q.tsq,
    'StartSel=<b>,StopSel=</b>,MaxFragments=2,MinWords=6,MaxWords=20'
  ) AS snippet,
  c.texto              AS page_text
FROM documentos_chunks c
JOIN documentos d ON d.id = c.doc_id, q
WHERE c.ts @@ q.tsq
"""

@router.get("/", summary="Búsqueda en contenido (FTS)", response_model=None)
def buscar_contenido(
    q: str = Query(..., min_length=2, description="Consulta de texto"),
    tipo: Optional[str] = Query(None, description="Filtro por tipo de documento"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    full_page: bool = Query(False, description="Si true, devuelve también el texto completo de la página"),
    db: Session = Depends(get_db),
    _user = Depends(require_cliente),  # exige sesión cliente
) -> Dict[str, Any]:
    q = q.strip()
    if not q:
        return {"query": q, "engine": "fts", "count": 0, "results": []}

    tipo = _validate_tipo(tipo)
    limit = _clamp(limit, 1, 100)
    offset = max(0, offset)

    sql = _SQL_BASE
    if tipo:
        sql += " AND d.tipo = :tipo\n"
    sql += "ORDER BY score DESC, d.id, c.pagina\nLIMIT :limit OFFSET :offset"

    params = {"q": q, "limit": limit, "offset": offset}
    if tipo:
        params["tipo"] = tipo

    rows = db.execute(text(sql), params).mappings().all()

    results: List[Dict[str, Any]] = []
    for r in rows:
        item = {
            "doc_id": r["doc_id"],
            "chunk_id": r["chunk_id"],
            "pagina": r["pagina"],
            "titulo": r["titulo"],
            "tipo": r["tipo"],
            "nombre_archivo": r["nombre_archivo"],
            "ruta_relativa": r["ruta_relativa"],
            "size_bytes": int(r["size_bytes"]) if r["size_bytes"] is not None else 0,
            "num_paginas": int(r["num_paginas"]) if r["num_paginas"] is not None else None,
            "score": float(r["score"]) if r["score"] is not None else None,
            "snippet": r["snippet"] or "",
        }
        if full_page:
            # Devuelve el texto crudo de la página (sin HTML)
            item["page_text"] = r["page_text"] or ""
        results.append(item)

    return {"query": q, "engine": "fts", "count": len(results), "results": results}

# 🔁 Ruta SIN slash (compat)
@router.get("", include_in_schema=False)
def buscar_contenido_no_slash(
    q: str = Query(..., min_length=2),
    tipo: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
    full_page: bool = False,
    db: Session = Depends(get_db),
    _user = Depends(require_cliente),
):
    return buscar_contenido(q=q, tipo=tipo, limit=limit, offset=offset, full_page=full_page, db=db, _user=_user)
