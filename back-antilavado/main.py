# main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings

# Importa los routers con alias claros (evita NameError y duplicados)
from app.routers import (
    auth as auth_routes,
    admin as admin_routes,
    cliente as cliente_routes,
    admin_docs as admin_docs_routes,
    cliente_docs as cliente_docs_routes,
)
from app.routers import files as files_routes  # <--- NUEVO
from app.routers import indexing as indexing_routes
from app.routers import search as search_routes
from app.routers import admin_index as admin_index_routes
from app.routers import cliente_search as cliente_search_routes
from app.routers import cliente_busqueda as cliente_busqueda_routes  # <-- NUEVO
from app.routers import cliente_ask



app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.APP_DEBUG,
)

# CORS (usa lo que ya tienes configurado en settings)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ALLOW_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health", tags=["Sistema"])
def health():
    return {"status": "ok"}

# Routers (usa los alias importados arriba)
app.include_router(auth_routes.router)
app.include_router(admin_routes.router)
app.include_router(cliente_routes.router)
app.include_router(admin_docs_routes.router)
app.include_router(cliente_docs_routes.router)
app.include_router(files_routes.router)  # <--- NUEVO
app.include_router(indexing_routes.router)
app.include_router(search_routes.router)
app.include_router(admin_index_routes.router)
app.include_router(cliente_search_routes.router)
app.include_router(cliente_busqueda_routes.router)  # <-- NUEVO
app.include_router(cliente_ask.router)



if __name__ == "__main__":
    import uvicorn
    # Ejecuta este archivo directamente: uvicorn main:app --reload ...
    uvicorn.run("main:app", host=settings.APP_HOST, port=settings.APP_PORT, reload=True)
