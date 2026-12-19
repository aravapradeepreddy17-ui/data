from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.api.routes import analysis, auth, dashboards, datasets, overview, rag, reports, visualizations
from app.core.config import get_settings
from app.core.firebase import init_firebase
from app.core.logging import logger

settings = get_settings()
limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="AI-Powered Excel Data Analysis and Visualization System Using RAG and LLMs",
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def on_startup():
    init_firebase()
    logger.info("%s backend started (environment=%s)", settings.APP_NAME, settings.ENVIRONMENT)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please try again."},
    )


@app.get(f"{settings.API_PREFIX}/health", tags=["System"])
async def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
        "services": {
            "gemini": "configured" if settings.gemini_configured else "not_configured",
            "firebase": "configured" if settings.firebase_configured else "not_configured",
            "rag_store": "local_numpy",
            "cloudinary": "configured" if settings.cloudinary_configured else "local_storage",
            "local_dev_mode": settings.LOCAL_DEV_MODE,
        },
    }


app.include_router(auth.router, prefix=settings.API_PREFIX)
app.include_router(overview.router, prefix=settings.API_PREFIX)
app.include_router(datasets.router, prefix=settings.API_PREFIX)
app.include_router(rag.router, prefix=settings.API_PREFIX)
app.include_router(analysis.router, prefix=settings.API_PREFIX)
app.include_router(visualizations.router, prefix=settings.API_PREFIX)
app.include_router(dashboards.router, prefix=settings.API_PREFIX)
app.include_router(reports.router, prefix=settings.API_PREFIX)
