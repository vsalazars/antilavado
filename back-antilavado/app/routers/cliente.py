from fastapi import APIRouter, Depends
from app.deps import require_cliente
from app.models import Usuario

router = APIRouter(prefix="/cliente", tags=["Cliente"])

@router.get("/dashboard")
def cliente_dashboard(user: Usuario = Depends(require_cliente)):
    return {
        "message": "Bienvenido al panel del cliente",
        "user": {"id": user.id, "nombre": user.nombre, "rol": user.rol},
    }
