from fastapi import APIRouter, Depends
from app.deps import require_admin
from app.models import Usuario

router = APIRouter(prefix="/admin", tags=["Admin"])

@router.get("/dashboard")
def admin_dashboard(user: Usuario = Depends(require_admin)):
    return {
        "message": "Bienvenido al dashboard de administrador",
        "user": {"id": user.id, "nombre": user.nombre, "rol": user.rol},
    }
