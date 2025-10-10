# app/routers/cliente_ask.py
from __future__ import annotations

import os
import json
import logging
from typing import List, Optional, Literal, TypedDict

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError, AliasChoices
from pydantic.config import ConfigDict

from sqlalchemy.orm import Session
from sqlalchemy import text, bindparam
from sqlalchemy.types import Integer, Text

from app.deps import get_db, require_cliente

# =========================================================
# Config & logger
# =========================================================
APP_DEBUG = os.getenv("APP_DEBUG", "false").lower() in {"1", "true", "yes", "y"}
ASK_MODEL = os.getenv("ASK_MODEL", "gpt-4o")
ASK_TEMP = float(os.getenv("ASK_TEMP", "0.2"))
ASK_MAX_TOKENS = int(os.getenv("ASK_MAX_TOKENS", "800"))

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")

HYBRID_W_VEC = float(os.getenv("HYBRID_W_VEC", "0.55"))
HYBRID_W_FTS = float(os.getenv("HYBRID_W_FTS", "0.35"))
HYBRID_W_TRGM = float(os.getenv("HYBRID_W_TRGM", "0.10"))
HYBRID_SEED_LIMIT = int(os.getenv("HYBRID_SEED_LIMIT", "400"))

logger = logging.getLogger("cliente_ask")
if APP_DEBUG:
    logging.basicConfig(level=logging.DEBUG, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
else:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

# =========================================================
# Tipos / modelos
# =========================================================
Engine = Literal["web", "fts", "phrase", "prox", "trgm", "hybrid"]

class AskPayload(BaseModel):
    """Compat: pregunta↔qtext, k↔topk. Ignora extras."""
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    pregunta: str = Field(..., min_length=2, validation_alias=AliasChoices("pregunta", "qtext"))
    k: int = Field(5, ge=1, le=50, validation_alias=AliasChoices("k", "topk"))
    engine: Engine = Field("hybrid")
    qvec: Optional[List[float] | str] = None
    diversity_by_doc: Optional[bool] = False  # aceptado, hoy no altera SQL

class Citation(TypedDict, total=False):
    chunk_id: int
    doc_id: int
    page: int
    start_offset: int
    end_offset: int
    score: float
    snippet: str
    url: Optional[str]
    note: Optional[str]
    title: Optional[str]          # <— NUEVO
    tipo: Optional[str]           # <— NUEVO (norma, lineamiento, etc.)
    nombre_archivo: Optional[str] # <— NUEVO


class AskApiResponse(BaseModel):
    answer: str
    citations: List[Citation]
    usage: Optional[dict] = None
    debug: Optional[dict] = None

# =========================================================
# Cliente OpenAI (embeddings y respuesta)
# =========================================================
try:
    from openai import OpenAI  # type: ignore
    _client = OpenAI()
except Exception as e:  # pragma: no cover
    logger.warning("No se pudo inicializar OpenAI client: %s", e)
    _client = None

def _ensure_embedding_vector(qtext: str, provided: Optional[List[float] | str]) -> str:
    """Retorna string literal pgvector: '[f1,f2,...]'."""
    if isinstance(provided, str):
        s = provided.strip()
        if s.startswith("[") and s.endswith("]"):
            return s
        raise ValueError("qvec string inválido; usa el literal '[...]'.")
    if isinstance(provided, list):
        return "[" + ",".join(f"{float(x):.8f}" for x in provided) + "]"
    if _client is None:
        raise RuntimeError("No hay cliente OpenAI para generar embeddings (qvec no provisto).")
    try:
        emb = _client.embeddings.create(model=EMBEDDING_MODEL, input=qtext)
        vec = emb.data[0].embedding
        return "[" + ",".join(f"{float(x):.8f}" for x in vec) + "]"
    except Exception as e:
        raise RuntimeError(f"Error generando embedding: {e}")

def _llm_answer_es(question: str, contexts: List[str]) -> tuple[str, dict]:
    """
    Respuesta breve en español, priorizando:
      1) Enumerar obligaciones SÓLO si están textualmente en contexto.
      2) Si el contexto sólo habla de transitorios/entrada en vigor, explicarlo y NO inventar.
      3) Devolver bullets y llamar explícitamente las lagunas (“no especificado en contexto”).
    """
    if _client is None:
        raise RuntimeError("OpenAI client no disponible para generar respuesta.")

    # Más contexto (hasta ~24k chars) y primeras 15 piezas
    joined = "\n\n".join(contexts[:15])[:24000]

    system = (
        "Eres un asistente legal en español. Responde en 6-10 líneas con bullets, "
        "basándote EXCLUSIVAMENTE en el contexto. No inventes.\n"
        "Si el contexto no enumera explícitamente obligaciones del Art. 18 frs. VII–XI, dilo claro.\n"
        "Prioriza: (a) qué SÍ dice el contexto (transitorios, plazos, autoridad, DOF, fechas), "
        "(b) qué NO especifica, (c) próximos pasos (‘consultar reglas de carácter general’)."
    )

    # “Plan de lectura” para empujar al modelo a buscar señales fuertes
    user = f"""
Pregunta: {question}

Instrucciones:
- Busca primero menciones exactas de “Artículo 18” y las fracciones “VII, VIII, IX, X, XI”.
- Si aparecen, enumera literalmente las obligaciones en bullets, citando documento/página entre corchetes.
- Si NO aparecen, explica que el contexto no las enumera y resume lo que SÍ dice (transitorios, plazos, autoridad).
- Cierra con “Próximo paso” indicando que deben revisarse las Reglas de Carácter General reformadas.

Devuelve:
- Lo que SÍ dice el contexto:
  • ...
- Lo que NO especifica el contexto:
  • ...
- Próximo paso: ...

Contexto:
{joined}
""".strip()

    chat = _client.chat.completions.create(
        model=ASK_MODEL,
        temperature=ASK_TEMP,
        max_tokens=ASK_MAX_TOKENS,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    answer = (chat.choices[0].message.content or "").strip()
    usage = {
        "prompt_tokens": getattr(chat.usage, "prompt_tokens", None),
        "completion_tokens": getattr(chat.usage, "completion_tokens", None),
        "total_tokens": getattr(chat.usage, "total_tokens", None),
        "model": ASK_MODEL,
    }
    return answer, usage

# =========================================================
# SQL híbrido con RERANKING dirigido (Artículo 18 + VII–XI + LFPIORPI)
# =========================================================
HYBRID_SQL = text(f"""
WITH params AS (
  SELECT CAST(:qtext AS text) AS qtext, CAST(:k AS int) AS topk
),
q AS (
  SELECT websearch_to_tsquery('spanish', p.qtext) AS tsq, p.qtext
  FROM params p
),
seed AS (
  SELECT
    c.id,
    c.doc_id,
    c.pagina,
    c.start_offset,
    c.end_offset,
    c.texto,
    (c.embedding <=> :qvec) AS dist_vec,
    ts_rank_cd(c.tsv_es, q.tsq) AS raw_fts,
    similarity(c.texto, q.qtext) AS raw_trgm
  FROM documentos_chunks c
  CROSS JOIN q
  WHERE (c.embedding IS NOT NULL OR c.tsv_es @@ q.tsq)
  ORDER BY (c.embedding <=> :qvec) ASC NULLS LAST, ts_rank_cd(c.tsv_es, q.tsq) DESC
  LIMIT {HYBRID_SEED_LIMIT}
),
ctx AS (
  SELECT
    s.id,
    s.doc_id,
    s.pagina,
    s.start_offset,
    s.end_offset,
    s.texto,
    s.dist_vec, s.raw_fts, s.raw_trgm,
    LAG(s.id)  OVER (PARTITION BY s.doc_id, s.pagina ORDER BY s.id)  AS prev_id,
    LEAD(s.id) OVER (PARTITION BY s.doc_id, s.pagina ORDER BY s.id)  AS next_id
  FROM seed s
),
joined AS (
  SELECT
    c.id,
    c.doc_id,
    c.pagina,
    c.start_offset,
    c.end_offset,
    CONCAT_WS(' ', COALESCE(pc.texto, ''), c.texto, COALESCE(nc.texto, '')) AS ctx_text,
    (1 - c.dist_vec) AS sim_vec,
    c.raw_fts,
    c.raw_trgm
  FROM ctx c
  LEFT JOIN documentos_chunks pc ON pc.id = c.prev_id
  LEFT JOIN documentos_chunks nc ON nc.id = c.next_id
),
norm AS (
  SELECT
    id, doc_id, pagina, start_offset, end_offset, ctx_text,
    (raw_fts  - MIN(raw_fts)  OVER()) / NULLIF(MAX(raw_fts)  OVER() - MIN(raw_fts)  OVER(), 0) AS n_fts,
    (raw_trgm - MIN(raw_trgm) OVER()) / NULLIF(MAX(raw_trgm)  OVER() - MIN(raw_trgm)  OVER(), 0) AS n_trgm,
    (sim_vec  - MIN(sim_vec)  OVER()) / NULLIF(MAX(sim_vec)  OVER() - MIN(sim_vec)  OVER(), 0) AS n_vec
  FROM joined
),
scored AS (
  SELECT
    id, doc_id, pagina, start_offset, end_offset, ctx_text,
    COALESCE(n_vec,  0) AS score_vec,
    COALESCE(n_fts,  0) AS score_fts,
    COALESCE(n_trgm, 0) AS score_trgm,
    ({HYBRID_W_VEC}*COALESCE(n_vec,0) + {HYBRID_W_FTS}*COALESCE(n_fts,0) + {HYBRID_W_TRGM}*COALESCE(n_trgm,0)) AS score
  FROM norm
)
SELECT
  s.id,
  s.doc_id,
  COALESCE(s.pagina, 0)       AS pagina,
  COALESCE(s.start_offset, 0) AS start_offset,
  COALESCE(s.end_offset, 0)   AS end_offset,
  s.ctx_text                  AS texto,
  s.score_vec, s.score_fts, s.score_trgm, s.score,
  -- BONUS: enfocar Art. 18 VII–XI + docs LFPIORPI
  (
    CASE WHEN s.ctx_text ~* 'art[ií]culo\\s*18' THEN 0.12 ELSE 0 END
    + CASE WHEN s.ctx_text ~* '\\b(VII|VIII|IX|X|XI)\\b' THEN 0.08 ELSE 0 END
    + CASE WHEN d.titulo ILIKE '%LFPIORPI%' THEN 0.05 ELSE 0 END
  ) AS bonus,
  (s.score +
    CASE WHEN s.ctx_text ~* 'art[ií]culo\\s*18' THEN 0.12 ELSE 0 END
    + CASE WHEN s.ctx_text ~* '\\b(VII|VIII|IX|X|XI)\\b' THEN 0.08 ELSE 0 END
    + CASE WHEN d.titulo ILIKE '%LFPIORPI%' THEN 0.05 ELSE 0 END
  ) AS score_final,
  d.tipo::text           AS tipo,
  d.titulo::text         AS titulo,
  d.nombre_archivo::text AS nombre_archivo,
  d.ruta_relativa::text  AS ruta_relativa
FROM scored s
JOIN documentos d ON d.id = s.doc_id
ORDER BY score_final DESC
LIMIT (SELECT topk FROM params)
""").bindparams(
    bindparam("qtext", type_=Text()),
    bindparam("k", type_=Integer()),
    bindparam("qvec"),
)

router = APIRouter(prefix="/cliente", tags=["Cliente - Preguntas/Ask"])

# =========================================================
# Helper: aceptar JSON o FormData con depuración y alias
# =========================================================
async def get_payload(request: Request) -> AskPayload:
    ctype = request.headers.get("content-type", "")
    raw_body = await request.body()

    if APP_DEBUG:
        preview = raw_body.decode("utf-8", errors="ignore")
        logger.debug("Content-Type: %s", ctype)
        logger.debug("Cuerpo recibido (preview): %s", (preview[:1000] + ("…[truncado]" if len(preview) > 1000 else "")))

    if "application/json" in ctype:
        try:
            data = json.loads(raw_body.decode("utf-8"))
            return AskPayload(**data)
        except ValidationError as ve:
            raise HTTPException(status_code=422, detail={"errors": ve.errors(), "body": data})
        except Exception as e:
            logger.error("Error parseando JSON: %s", e)
            raise HTTPException(status_code=400, detail="JSON inválido")

    # Form
    try:
        form = await request.form()
        data = dict(form)
        if "k" in data:
            try:
                data["k"] = int(data["k"])
            except Exception:
                pass
        if "topk" in data and "k" not in data:
            try:
                data["topk"] = int(data["topk"])
            except Exception:
                pass
        if "qvec" in data and isinstance(data["qvec"], str):
            s = data["qvec"].strip()
            if s.startswith("[") and s.endswith("]"):
                pass
        return AskPayload(**data)
    except Exception as e:
        logger.error("Error parseando FormData/x-www-form-urlencoded: %s", e)

    raise HTTPException(
        status_code=415,
        detail="Content-Type no soportado. Usa 'application/json' o formulario (multipart/x-www-form-urlencoded).",
    )

# =========================================================
# Endpoint principal: devuelve AskApiResponse que tu front espera
# =========================================================
@router.post("/ask", response_model=AskApiResponse, dependencies=[Depends(require_cliente)])
async def ask_endpoint(payload: AskPayload = Depends(get_payload), db: Session = Depends(get_db)) -> AskApiResponse:
    qtext = payload.pregunta.strip()
    if not qtext:
        raise HTTPException(status_code=422, detail="La pregunta no puede estar vacía.")
    k = max(1, min(50, payload.k))

    # Embedding
    try:
        qvec_lit = _ensure_embedding_vector(qtext, payload.qvec)
    except Exception as e:
        logger.exception("Fallo generando/normalizando embedding: %s", e)
        raise HTTPException(status_code=500, detail=f"No se pudo obtener el embedding: {e}")

    # Recuperación
    try:
        rows = db.execute(HYBRID_SQL, {"qtext": qtext, "qvec": qvec_lit, "k": k}).mappings().all()
    except Exception as e:
        logger.exception("Error SQL al recuperar contexto: %s", e)
        raise HTTPException(status_code=500, detail=f"Error al recuperar contexto: {e}")

    # Construir citations base
    citations: List[Citation] = []
    for r in rows[:k]:
        chunk_id = int(r.get("id") or 0)
        doc_id = int(r.get("doc_id") or 0)
        page = int(r.get("pagina") or 0)
        start_offset = int(r.get("start_offset") or 0)
        end_offset = int(r.get("end_offset") or 0)
        snippet = (r.get("texto") or "").strip()
        score = float(r.get("score_final") or r.get("score") or 0.0)

        # (opcional) URL directa al visor nativo si tu servicio de archivos está mapeado así
        tipo = r.get("tipo") or "norma"
        nombre_archivo = (r.get("nombre_archivo") or "").replace(" ", "%20")
        url = f"/api/files/{tipo}/{nombre_archivo}#page={page}" if nombre_archivo else None

        citations.append(Citation(
            chunk_id=chunk_id,
            doc_id=doc_id,
            page=page,
            start_offset=start_offset,
            end_offset=end_offset,
            score=score,
            snippet=snippet,
            url=url,
        ))

    # Query focusing: primero trozos que mencionen Art. 18 + VII–XI
    strong, weak = [], []
    for c in citations:
        t = c["snippet"].lower()
        has_art18 = ("artículo 18" in t) or ("articulo 18" in t)
        has_roman = any(x in c["snippet"] for x in [" VII", " VIII", " IX", " X", " XI"])
        (strong if (has_art18 and has_roman) else weak).append(c)

    ordered = strong + weak
    contexts = [
        f"[doc {c['doc_id']} pág. {c['page']}] {c['snippet']}"
        for c in ordered[:k]
    ]

    # Generar respuesta con LLM o fallback
    usage: dict | None = None
    if contexts:
        try:
            answer, usage = _llm_answer_es(qtext, contexts)
            if not answer:
                raise RuntimeError("Respuesta vacía del modelo")
        except Exception as e:
            logger.warning("Fallo LLM; usando fallback extractivo: %s", e)
            bullets = "\n".join(f"• {c['snippet'][:400]}" for c in ordered[: min(5, len(ordered))])
            answer = f"No pude generar una síntesis automática; te dejo los fragmentos más relevantes:\n\n{bullets}"
    else:
        answer = "No encontré pasajes relevantes para responder con base en tus documentos."
        citations = []

    if APP_DEBUG:
        logger.debug("Devolviendo %d citas (k=%d, engine=%s)", len(citations), k, payload.engine)

    debug: dict | None = None
    if APP_DEBUG:
        debug = {
            "engine": payload.engine,
            "k": k,
            "diversity_by_doc": payload.diversity_by_doc,
            "weights": {"vec": HYBRID_W_VEC, "fts": HYBRID_W_FTS, "trgm": HYBRID_W_TRGM},
            "seed_limit": HYBRID_SEED_LIMIT,
            "rows": len(rows),
            "strong_first": len(strong),
        }

    return AskApiResponse(answer=answer, citations=ordered, usage=usage, debug=debug)

# =========================================================
# Endpoint de depuración (eco)
# =========================================================
@router.post("/ask-debug")
async def ask_debug(request: Request):
    ctype = request.headers.get("content-type", "")
    raw = await request.body()
    preview = raw.decode("utf-8", errors="ignore")
    preview_out = preview[:4000] + ("…[truncado]" if len(preview) > 4000 else "")

    json_obj = None
    json_error = None
    try:
        json_obj = json.loads(preview)
    except Exception as e:
        json_error = str(e)

    validation = None
    validation_errors = None
    if isinstance(json_obj, dict):
        try:
            validation = AskPayload(**json_obj).model_dump()
        except ValidationError as ve:
            validation_errors = ve.errors()

    return JSONResponse(
        content={
            "content_type": ctype,
            "raw_preview": preview_out,
            "json_parsed": json_obj,
            "json_error": json_error,
            "validation_parsed": validation,
            "validation_errors": validation_errors,
            "hint": {
                "json": {
                    "example_body": {
                        "qtext": "¿Qué disposiciones se aplican de forma supletoria según el Artículo 4?",
                        "topk": 8,
                        "engine": "hybrid"
                    }
                },
                "curl": "curl -i http://127.0.0.1:8000/cliente/ask -H 'Content-Type: application/json' -d '{\"qtext\":\"texto\",\"topk\":8,\"engine\":\"hybrid\"}'"
            }
        }
    )
