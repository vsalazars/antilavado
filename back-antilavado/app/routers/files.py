# app/routers/files.py
import os
import re
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse
from app.core.config import settings

router = APIRouter(prefix="/files", tags=["Archivos"])

SAFE_RX = re.compile(r"^[a-z0-9._\-]+$", re.IGNORECASE)

def _safe_join(base: str, *paths: str) -> str:
    # Evita path traversal
    joined = os.path.abspath(os.path.join(base, *paths))
    base_abs = os.path.abspath(base)
    if not joined.startswith(base_abs + os.sep):
        raise HTTPException(status_code=400, detail="Ruta inválida.")
    return joined

@router.get("/{tipo}/{filename}")
def get_pdf(tipo: str, filename: str):
    # filename lo generas slugificado al subir; validamos por seguridad
    if not SAFE_RX.match(filename):
        raise HTTPException(status_code=400, detail="Nombre de archivo inválido.")
    full_path = _safe_join(settings.UPLOAD_ROOT, tipo, filename)
    if not os.path.exists(full_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No encontrado")

    headers = {
        "Content-Disposition": f'inline; filename="{filename}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "public, max-age=3600",
    }
    return FileResponse(full_path, media_type="application/pdf", headers=headers)
