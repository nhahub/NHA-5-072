from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from config.settings import settings
from src.api.routes.health import router as health_router
from src.api.routes.research import router as research_router
from src.api.routes.properties import router as properties_router
from src.api.routes.financial import router as financial_router
from src.api.routes.benchmarks import router as benchmarks_router

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def create_app() -> FastAPI:
    app = FastAPI(
        title="Atlas AQAR",
        description="Agentic AI-Driven Real-Estate Research and Investment Intelligence System",
        version=settings.VERSION,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include API Routers
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(research_router, prefix="/api/v1")
    app.include_router(properties_router, prefix="/api/v1")
    app.include_router(financial_router, prefix="/api/v1")
    app.include_router(benchmarks_router, prefix="/api/v1")

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

        @app.get("/", include_in_schema=False)
        @app.get("/app", include_in_schema=False)
        def serve_web_app() -> FileResponse:
            return FileResponse(WEB_DIR / "index.html")

    return app


app = create_app()
