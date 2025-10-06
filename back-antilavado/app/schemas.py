# app/schemas.py
from __future__ import annotations

from datetime import datetime
from typing import Optional, Literal, Any, Dict

from pydantic import BaseModel, EmailStr

from typing import List  # ya lo usas arriba probablemente

# =========================
# Usuarios / Auth
# =========================

UserRole = Literal["administrador", "cliente"]


class UserOut(BaseModel):
    id: int
    nombre: str
    apellidos: str
    correo: EmailStr
    rol: UserRole
    activo: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class LoginInput(BaseModel):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    user: UserOut


# =========================
# Documentos
# =========================

DocType = Literal["norma", "lineamiento", "guia", "manual", "procedimiento"]


class DocumentoOut(BaseModel):
    id: int
    tipo: DocType
    titulo: str
    descripcion: Optional[str] = None
    nombre_archivo: str
    ruta_relativa: str
    mime_type: str
    size_bytes: int
    sha256: str
    subido_por: int
    created_at: datetime
    updated_at: datetime

    # Metadatos PDF (opcionales)
    num_paginas: Optional[int] = None
    meta_pdf: Optional[Dict[str, Any]] = None

    class Config:
        from_attributes = True


# --- Búsqueda (resultados por chunk) ---

class SearchItem(BaseModel):
    chunk_id: int
    doc_id: int
    tipo: Literal["norma", "lineamiento", "guia", "manual", "procedimiento"]
    pagina: int | None = None
    start_char: int | None = None
    end_char: int | None = None

    # Metadatos del documento
    titulo_doc: str
    nombre_archivo: str
    ruta_relativa: str

    # Ranking y snippet
    rank: float
    snippet: str

class SearchResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[SearchItem]
