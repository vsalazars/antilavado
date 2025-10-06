from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from app.db.database import SessionLocal
from app.models import Usuario
from app.security import decode_jwt

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_current_user(request: Request, db: Session = Depends(get_db)) -> Usuario:
    token = request.cookies.get("session")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No autenticado")
    try:
        payload = decode_jwt(token)
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token inválido")

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token inválido")

    user = db.query(Usuario).filter(Usuario.id == int(user_id), Usuario.activo.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario no disponible")
    return user

def require_admin(user: Usuario = Depends(get_current_user)) -> Usuario:
    if user.rol != "administrador":
        raise HTTPException(status_code=403, detail="Requiere rol administrador")
    return user

def require_cliente(user: Usuario = Depends(get_current_user)) -> Usuario:
    if user.rol != "cliente":
        raise HTTPException(status_code=403, detail="Requiere rol cliente")
    return user


def require_cliente_or_admin(user: Usuario = Depends(get_current_user)) -> Usuario:
    """
    Permite acceso a usuarios con rol 'cliente' o 'administrador'.
    Útil para endpoints del área cliente que también puede supervisar un admin.
    """
    if not user.activo:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Usuario inactivo")
    if user.rol not in ("cliente", "administrador"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No autorizado")
    return user