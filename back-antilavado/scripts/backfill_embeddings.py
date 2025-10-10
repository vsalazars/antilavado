# back-antilavado/scripts/backfill_embeddings.py
import os, time, hashlib, math
from typing import List, Tuple
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

# --- Carga de variables de entorno ---
load_dotenv()

# Preferimos DATABASE_URL si viene; si trae "+psycopg2" lo normalizamos.
_raw_dsn = os.getenv("PG_DSN") or os.getenv("DATABASE_URL") or "dbname=antilavado_db user=postgres host=127.0.0.1"
if _raw_dsn.startswith("postgresql+psycopg2://"):
    PG_DSN = _raw_dsn.replace("postgresql+psycopg2://", "postgresql://", 1)
elif _raw_dsn.startswith("postgres+psycopg2://"):
    PG_DSN = _raw_dsn.replace("postgres+psycopg2://", "postgresql://", 1)
else:
    PG_DSN = _raw_dsn

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "1536"))

if not OPENAI_API_KEY:
    raise SystemExit("Falta OPENAI_API_KEY en el entorno (.env).")

# SDK OpenAI (>= 1.x)
from openai import OpenAI
client = OpenAI(api_key=OPENAI_API_KEY)

BATCH_SIZE = 64
MAX_RETRIES = 5
SLEEP_BASE = 1.2

def sha256_text(s: str) -> str:
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()

def vector_literal(vec: List[float]) -> str:
    # Literal para pgvector: '[v1,v2,...]'
    return "[" + ",".join(f"{x:.8f}" for x in vec) + "]"

def fetch_pending_chunks(cur, limit: int) -> List[Tuple[int, str]]:
    """
    Trae chunks sin embedding.
    """
    cur.execute(
        """
        SELECT id, texto
        FROM documentos_chunks
        WHERE embedding IS NULL
        ORDER BY id
        LIMIT %s
        """,
        (limit,),
    )
    return cur.fetchall()

def ensure_sha256(cur, rows: List[Tuple[int, str]]):
    """
    Rellena sha256_texto si viene NULL para las filas provistas.
    """
    params = []
    for rid, txt in rows:
        params.append((sha256_text(txt), rid))
    psycopg2.extras.execute_batch(
        cur,
        """
        UPDATE documentos_chunks
           SET sha256_texto = COALESCE(sha256_texto, %s)
         WHERE id = %s
        """,
        params,
        page_size=200,
    )

def embed_batch(texts: List[str]) -> List[List[float]]:
    # Retries con backoff
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = client.embeddings.create(
                model=EMBEDDING_MODEL,
                input=texts,
                # Si usas text-embedding-3-large y quieres 1536 dims, ajusta aquí (p.ej. dimensions=1536)
                dimensions=EMBEDDING_DIM,
            )
            return [d.embedding for d in resp.data]
        except Exception as e:
            if attempt == MAX_RETRIES:
                raise
            time.sleep(SLEEP_BASE * (2 ** (attempt - 1)))

def count_pending(cur) -> int:
    cur.execute("SELECT COUNT(*) FROM documentos_chunks WHERE embedding IS NULL")
    return int(cur.fetchone()[0])

def count_total(cur) -> int:
    cur.execute("SELECT COUNT(*) FROM documentos_chunks")
    return int(cur.fetchone()[0])

def main():
    print(f"Conectando a PostgreSQL con DSN: {PG_DSN!r}")
    conn = psycopg2.connect(PG_DSN)
    conn.autocommit = False
    total_insertados = 0

    try:
        with conn.cursor() as cur:
            tot = count_total(cur)
            pen = count_pending(cur)
            print(f"documentos_chunks: total={tot}, pendientes={pen}")

            while True:
                rows = fetch_pending_chunks(cur, BATCH_SIZE)
                if not rows:
                    break

                # Aseguramos sha256_texto
                ensure_sha256(cur, rows)

                ids = [rid for (rid, _) in rows]
                texts = [(txt or "") for (_, txt) in rows]

                # Llamada a OpenAI
                vecs = embed_batch(texts)
                assert len(vecs) == len(ids)

                # Guardar embeddings y modelo
                updates = []
                for rid, vec in zip(ids, vecs):
                    updates.append((EMBEDDING_MODEL, vector_literal(vec), rid))

                psycopg2.extras.execute_batch(
                    cur,
                    """
                    UPDATE documentos_chunks
                       SET modelo_embedding = %s,
                           embedding = %s::vector
                     WHERE id = %s
                    """,
                    updates,
                    page_size=200
                )
                conn.commit()

                total_insertados += len(ids)
                pen = count_pending(cur)
                print(f"+{len(ids)} embeddings (acumulado: {total_insertados}) · pendientes={pen}")

        print(f"Listo. Embeddings insertados: {total_insertados}")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

if __name__ == "__main__":
    main()
