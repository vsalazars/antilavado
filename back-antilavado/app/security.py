import bcrypt
import time
import jwt
from typing import Any, Dict, Optional
from datetime import datetime, timedelta, timezone
from app.core.config import settings

def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False

def _get_signing_keys():
    alg = settings.JWT_ALG.upper()
    if alg == "HS256":
        if not settings.JWT_SECRET:
            raise RuntimeError("JWT_SECRET requerido para HS256")
        return settings.JWT_SECRET, None, alg
    elif alg == "RS256":
        if not settings.JWT_PRIVATE_KEY or not settings.JWT_PUBLIC_KEY:
            raise RuntimeError("JWT_PRIVATE_KEY/JWT_PUBLIC_KEY requeridos para RS256")
        return settings.JWT_PRIVATE_KEY, settings.JWT_PUBLIC_KEY, alg
    else:
        raise RuntimeError(f"Algoritmo JWT no soportado: {alg}")

def create_jwt(sub: str | int, role: str, extra: Optional[Dict[str, Any]] = None) -> str:
    priv, _pub, alg = _get_signing_keys()
    now = datetime.now(tz=timezone.utc)
    exp = now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload: Dict[str, Any] = {
        "sub": str(sub),
        "role": role,
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    if extra:
        payload.update(extra)
    token = jwt.encode(payload, priv, algorithm=alg)
    return token

def decode_jwt(token: str) -> Dict[str, Any]:
    priv_or_secret, pub, alg = _get_signing_keys()
    key = pub if pub else priv_or_secret
    return jwt.decode(token, key=key, algorithms=[alg])
