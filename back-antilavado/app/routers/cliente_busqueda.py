# app/routers/cliente_busqueda.py
from typing import Literal, Optional, TypedDict, List, Dict, Any
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.deps import get_db, require_cliente
from app.models import DocType  # Enum: norma, lineamiento, guia, manual, procedimiento

router = APIRouter(prefix="/cliente", tags=["Cliente - Búsqueda"])

Engine = Literal["web", "fts", "phrase", "prox", "trgm", "hybrid"]
DocTypeLiteral = Literal["norma", "lineamiento", "guia", "manual", "procedimiento"]


class Facet(TypedDict):
    tipo: DocTypeLiteral
    c: int


class SearchResult(TypedDict, total=False):
    doc_id: int
    chunk_id: int
    pagina: int
    titulo: str
    tipo: DocTypeLiteral
    nombre_archivo: str
    ruta_relativa: str
    size_bytes: int
    num_paginas: Optional[int]
    score: Optional[float]
    snippet: str
    page_text: Optional[str]


class SearchResponse(TypedDict):
    query: str
    engine: Engine
    count: int
    results: List[SearchResult]
    facets: List[Facet]


# -------- helpers --------
def _normalize_engine(engine: str) -> Engine:
    e = engine.lower().strip()
    if e == "web":
        return "web"
    if e in ("fts", "phrase", "prox", "trgm", "hybrid"):
        return e  # type: ignore[return-value]
    raise HTTPException(
        status_code=400,
        detail="engine inválido (usa web|fts|phrase|prox|trgm|hybrid)",
    )


def _build_proximity_tsquery_str(q: str, k: int = 3) -> str:
    # Convierte una cadena a tsquery de proximidad: "a <k> b <k> c"
    import re

    toks = [t for t in re.findall(r"[0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", q, flags=re.UNICODE)]
    toks = [t.lower() for t in toks if t.strip()]
    if not toks:
        return ""
    if len(toks) == 1:
        return toks[0]
    return f" <{k}> ".join(toks)


# -------- constantes SQL --------
# Usamos c.tsv_es (no c.ts)
FTS_RANK = "ts_rank(c.tsv_es, q.tsq)"
FTS_MATCH = "c.tsv_es @@ q.tsq"

# Headline: spanish + unaccent(c.texto) para resaltar sin acentos
FTS_HEADLINE = (
    "ts_headline('spanish', unaccent(c.texto), q.tsq, "
    "'MaxFragments=2, MinWords=6, MaxWords=22, StartSel=<b>, StopSel=</b>')"
)

# pg_trgm: ¡casteamos el parámetro a text para evitar 'unknown'!
TRGM_SIM = "similarity(c.texto, (:q)::text)"
TRGM_PRED = "(c.texto ILIKE ('%' || :q || '%') OR c.texto % (:q)::text)"

BASE_FROM = """
FROM documentos_chunks c
JOIN documentos d ON d.id = c.doc_id
"""


@router.get("/buscar2", dependencies=[Depends(require_cliente)])
@router.get("/buscar2/", dependencies=[Depends(require_cliente)])
def buscar2(
    *,
    db: Session = Depends(get_db),
    q: str = Query(..., min_length=1, description="Consulta"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    engine: str = Query("web", description="web|fts|phrase|prox|trgm|hybrid"),
    tipo: Optional[DocType] = Query(None, description="Filtro por tipo de documento"),
    full_page: bool = Query(False, description="Incluir texto completo de la página"),
    prox_k: int = Query(3, ge=1, le=10, description="Distancia de proximidad para engine=prox"),
) -> SearchResponse:
    q_norm = q.strip()
    if not q_norm:
        return {"query": q_norm, "engine": "web", "count": 0, "results": [], "facets": []}

    eng: Engine = _normalize_engine(engine)

    # Filtro tipo (string o None)
    tipo_value: Optional[str] = (
        tipo.value if isinstance(tipo, DocType) else (tipo if isinstance(tipo, str) else None)
    )

    # Construir CTE/where/score/headline
    sql_cte = ""
    where_pred = ""
    score_expr = ""
    headline_expr = ""
    params: Dict[str, Any] = {
        "q": q_norm,
        "limit": limit,
        "offset": offset,
        "tipo": tipo_value,
        "full_page": full_page,
    }

    if eng in ("web", "fts"):
        # web se comporta como FTS "plainto_tsquery"
        sql_cte = "WITH q AS (SELECT plainto_tsquery('spanish', unaccent(:q)) AS tsq)\n"
        where_pred = FTS_MATCH
        score_expr = FTS_RANK
        headline_expr = FTS_HEADLINE

    elif eng == "phrase":
        sql_cte = "WITH q AS (SELECT phraseto_tsquery('spanish', unaccent(:q)) AS tsq)\n"
        where_pred = FTS_MATCH
        score_expr = FTS_RANK
        headline_expr = FTS_HEADLINE

    elif eng == "prox":
        tsq_str = _build_proximity_tsquery_str(q_norm, prox_k)
        if not tsq_str:
            raise HTTPException(status_code=400, detail="No hay tokens válidos para proximidad.")
        params["tsq_str"] = tsq_str
        sql_cte = "WITH q AS (SELECT to_tsquery('spanish', :tsq_str) AS tsq)\n"
        where_pred = FTS_MATCH
        score_expr = FTS_RANK
        headline_expr = FTS_HEADLINE

    elif eng == "trgm":
        # CTE 'q' solo para que ts_headline funcione igual
        sql_cte = "WITH q AS (SELECT plainto_tsquery('spanish', unaccent(:q)) AS tsq)\n"
        where_pred = TRGM_PRED
        score_expr = TRGM_SIM
        headline_expr = FTS_HEADLINE

    elif eng == "hybrid":
        sql_cte = "WITH q AS (SELECT plainto_tsquery('spanish', unaccent(:q)) AS tsq)\n"
        where_pred = f"({FTS_MATCH} OR {TRGM_PRED})"
        # ponderación simple (ajusta pesos si lo deseas)
        score_expr = f"(0.7*{FTS_RANK} + 0.3*{TRGM_SIM})"
        headline_expr = FTS_HEADLINE

    # -------- COUNT --------
    count_sql = (
        sql_cte
        + "SELECT COUNT(*) AS n\n"
        + BASE_FROM
        + (" , q\n" if "q AS (" in sql_cte else "")
        + "WHERE "
        + where_pred
        + " AND (:tipo IS NULL OR d.tipo::text = :tipo)"
    )
    total = int(db.execute(text(count_sql), params).scalar() or 0)
    if total == 0:
        return {"query": q_norm, "engine": eng, "count": 0, "results": [], "facets": []}

    # -------- FACETS --------
    # Facetas por tipo (no aplicamos el filtro 'tipo' para mostrar la distribución global sobre la query)
    facets_sql = (
        sql_cte
        + "SELECT d.tipo::text AS tipo, COUNT(*) AS c\n"
        + BASE_FROM
        + (" , q\n" if "q AS (" in sql_cte else "")
        + "WHERE "
        + where_pred
        + " GROUP BY d.tipo"
    )
    facet_rows = db.execute(text(facets_sql), params).mappings().all()
    facets: List[Facet] = [{"tipo": r["tipo"], "c": int(r["c"])} for r in facet_rows]

    # -------- PAGE SELECT --------
    select_sql = (
        sql_cte
        + "SELECT\n"
        + "  c.id AS chunk_id,\n"
        + "  c.doc_id AS doc_id,\n"
        + "  c.pagina AS pagina,\n"
        + "  d.titulo AS titulo,\n"
        + "  d.tipo::text AS tipo,\n"
        + "  d.nombre_archivo AS nombre_archivo,\n"
        + "  d.ruta_relativa AS ruta_relativa,\n"
        + "  d.size_bytes AS size_bytes,\n"
        + "  d.num_paginas AS num_paginas,\n"
        + f"  {score_expr} AS score,\n"
        + f"  {headline_expr} AS snippet,\n"
        + "  CASE WHEN :full_page THEN LEFT(c.texto, 10000) ELSE NULL END AS page_text\n"
        + BASE_FROM
        + (" , q\n" if "q AS (" in sql_cte else "")
        + "WHERE "
        + where_pred
        + " AND (:tipo IS NULL OR d.tipo::text = :tipo)\n"
        + "ORDER BY score DESC NULLS LAST, d.id, c.pagina, c.id\n"
        + "LIMIT :limit OFFSET :offset"
    )

    rows = db.execute(text(select_sql), params).mappings().all()

    results: List[SearchResult] = []
    for r in rows:
        results.append(
            {
                "doc_id": int(r["doc_id"]),
                "chunk_id": int(r["chunk_id"]),
                "pagina": int(r["pagina"]),
                "titulo": r["titulo"],
                "tipo": r["tipo"],
                "nombre_archivo": r["nombre_archivo"],
                "ruta_relativa": r["ruta_relativa"],
                "size_bytes": int(r["size_bytes"]) if r["size_bytes"] is not None else 0,
                "num_paginas": int(r["num_paginas"]) if r["num_paginas"] is not None else None,
                "score": float(r["score"]) if r["score"] is not None else None,
                "snippet": r["snippet"] or "",
                **({"page_text": r["page_text"]} if full_page else {}),
            }
        )

    return {
        "query": q_norm,
        "engine": eng,
        "count": total,
        "results": results,
        "facets": facets,
    }
