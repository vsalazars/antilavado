from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.deps import get_db, require_admin
from app.models import Documento, Usuario
from app.services.indexer import index_document

router = APIRouter(prefix="/admin/index", tags=["Admin-Index"])

@router.post("/doc/{doc_id}")
def index_one(doc_id: int, db: Session = Depends(get_db), admin: Usuario = Depends(require_admin)):
    doc = db.query(Documento).filter(Documento.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Documento no encontrado")
    count = index_document(db, doc)
    return {"ok": True, "doc_id": doc_id, "chunks": count}

@router.post("/all")
def index_all(db: Session = Depends(get_db), admin: Usuario = Depends(require_admin)):
    docs = db.query(Documento).all()
    total_chunks = 0
    for doc in docs:
        total_chunks += index_document(db, doc)
    return {"ok": True, "docs": len(docs), "chunks": total_chunks}
