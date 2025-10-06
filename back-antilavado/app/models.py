# app/models.py
import enum
from sqlalchemy import (
    Column,
    BigInteger,
    Text,
    Boolean,
    DateTime,
    func,
    ForeignKey,
)
from sqlalchemy.dialects.postgresql import ENUM, CITEXT, JSONB
from sqlalchemy.orm import declarative_base

Base = declarative_base()

# ---------------------------
# Usuarios
# ---------------------------

class UserRole(str, enum.Enum):
    administrador = "administrador"
    cliente = "cliente"

UserRoleEnum = ENUM(
    UserRole.administrador.value,
    UserRole.cliente.value,
    name="userrole",
    create_type=False,  # ya existe en DB
)

class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    rol = Column(UserRoleEnum, nullable=False, server_default="cliente")
    nombre = Column(Text, nullable=False)
    apellidos = Column(Text, nullable=False)
    correo = Column(CITEXT(), nullable=False, unique=True)
    password_hash = Column(Text, nullable=False)
    activo = Column(Boolean, nullable=False, server_default="true")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

# ---------------------------
# Documentos
# ---------------------------

class DocType(str, enum.Enum):
    norma = "norma"
    lineamiento = "lineamiento"
    guia = "guia"
    manual = "manual"
    procedimiento = "procedimiento"

DocTypeEnum = ENUM(
    DocType.norma.value,
    DocType.lineamiento.value,
    DocType.guia.value,
    DocType.manual.value,
    DocType.procedimiento.value,
    name="doctype",
    create_type=False,  # ya existe por SQL
)

class Documento(Base):
    __tablename__ = "documentos"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    tipo = Column(DocTypeEnum, nullable=False)
    titulo = Column(Text, nullable=False)
    descripcion = Column(Text, nullable=True)
    nombre_archivo = Column(Text, nullable=False)
    ruta_relativa = Column(Text, nullable=False)  # p.ej. "norma/archivo.pdf"
    mime_type = Column(Text, nullable=False)
    size_bytes = Column(BigInteger, nullable=False)
    sha256 = Column(Text, nullable=False, unique=True)
    subido_por = Column(
        BigInteger,
        ForeignKey("usuarios.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    num_paginas = Column(BigInteger, nullable=True)   # o Integer si prefieres
    meta_pdf = Column(JSONB, nullable=True)

    # ---- nuevos campos para el indexador (ya existen en la DB) ----
    indexado = Column(Boolean, nullable=False, server_default="false")
    indexado_at = Column(DateTime(timezone=True), nullable=True)
