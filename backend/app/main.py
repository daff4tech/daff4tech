from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import FRONTEND_DIST_DIR, ensure_directories
from .db.database import init_db
from .providers.registry import provider_registry
from .routers import assets, projects, providers, render, workflow


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_directories()
    init_db()
    provider_registry.seed_defaults()
    yield


app = FastAPI(
    title="AI Animation Studio API",
    version="1.0.0",
    description="Zero-Cost-First Multi-Agent Story-to-Animation Production Workspace",
    lifespan=lifespan,
)

# Full Live Preview / Proxy compatibility (host-agnostic CORS + relative URLs)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects.router)
app.include_router(workflow.router)
app.include_router(assets.router)
app.include_router(providers.router)
app.include_router(render.router)


@app.get("/api/health")
def health_check():
    return {"ok": True, "service": "ai-animation-studio", "version": "1.0.0"}


# Serve built frontend SPA when available (single-port production mode)
if FRONTEND_DIST_DIR.exists() and (FRONTEND_DIST_DIR / "index.html").exists():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith(("api/", "media/", "ws/")) or full_path in {"api", "media", "ws"}:
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (FRONTEND_DIST_DIR / full_path).resolve()
        if full_path and candidate.exists() and candidate.is_file() and str(candidate).startswith(str(FRONTEND_DIST_DIR.resolve())):
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST_DIR / "index.html"))
