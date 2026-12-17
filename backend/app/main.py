from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, engine
from app.routers import (
    admin_router,
    analysis_router,
    auth_router,
    cases_router,
    evidence_router,
    station_router,
)


def create_app() -> FastAPI:
    Base.metadata.create_all(bind=engine)

    app = FastAPI(
        title="CrimeLens AI – Intelligent Police Investigation System",
        version="1.0.0",
        description="Multi-tenant Zero-Trust Police Investigation & Guarded Multimodal AI Platform",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth_router.router)
    app.include_router(admin_router.router)
    app.include_router(station_router.router)
    app.include_router(cases_router.router)
    app.include_router(evidence_router.router)
    app.include_router(analysis_router.router)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "service": "CrimeLens AI"}

    return app


app = create_app()
