# app/routers/auth.py
from fastapi import APIRouter, Depends, Response, HTTPException, status
from sqlalchemy.orm import Session
from app.schemas import LoginInput, LoginResponse, UserOut
from app.models import Usuario
from app.security import verify_password, create_jwt
from app.core.config import settings
from app.deps import get_db, get_current_user

router = APIRouter(prefix="/auth", tags=["Auth"])

def _cookie_domain() -> str | None:
    """
    Devuelve el dominio a usar para las cookies.
    - En dev, forzamos 'localhost' para que el navegador guarde cookies en http://localhost:3000
      (evita el mismatch con 127.0.0.1).
    - En otros entornos, usamos settings.COOKIE_DOMAIN si está definido; si no, None
      (None = usar el host actual).
    """
    env = (settings.APP_ENV or "").lower()
    if env == "dev":
        return "localhost"
    return settings.COOKIE_DOMAIN or None

def _set_auth_cookies(response: Response, token: str, role: str):
    """
    Setea cookies de sesión:
      - session: JWT HttpOnly (no accesible por JS)
      - role   : rol en texto (no sensible) para middleware del front
    """
    common_kwargs = {
        "secure": settings.COOKIE_SECURE,        # false en dev http
        "samesite": settings.COOKIE_SAMESITE,    # "lax" recomendado en dev
        "path": "/",
        "max_age": settings.JWT_EXPIRE_MINUTES * 60,
    }
    domain = _cookie_domain()  # ver docstring

    # JWT en HttpOnly
    response.set_cookie(
        key="session",
        value=token,
        httponly=True,
        domain=domain,
        **common_kwargs,
    )
    # Rol legible para middleware (no sensible)
    response.set_cookie(
        key="role",
        value=role,
        httponly=False,
        domain=domain,
        **common_kwargs,
    )

def _clear_auth_cookies(response: Response):
    domain = _cookie_domain()
    response.delete_cookie(key="session", domain=domain, path="/")
    response.delete_cookie(key="role", domain=domain, path="/")

@router.post("/login", response_model=LoginResponse)
def login(data: LoginInput, response: Response, db: Session = Depends(get_db)):
    # Busca por correo (case-insensitive si usas CITEXT)
    user = db.query(Usuario).filter(Usuario.correo == data.email).first()
    if not user or not user.activo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas",
        )

    if not verify_password(data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas",
        )

    token = create_jwt(sub=user.id, role=user.rol)
    _set_auth_cookies(response, token, user.rol)

    return LoginResponse(user=UserOut.model_validate(user))

@router.post("/logout")
def logout(response: Response):
    _clear_auth_cookies(response)
    return {"ok": True}

@router.get("/me", response_model=UserOut)
def me(user: Usuario = Depends(get_current_user)):
    return UserOut.model_validate(user)
