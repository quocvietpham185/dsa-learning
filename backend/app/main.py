"""Algorithm Learning System — FastAPI entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.routers import roadmap, theory, quiz, practice, dashboard, ai, admin


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: init DB with WAL mode + create tables."""
    await init_db()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

# CORS — allow web app and extension origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(roadmap.router)
app.include_router(theory.router)
app.include_router(quiz.router)
app.include_router(practice.router)
app.include_router(dashboard.router)
app.include_router(ai.router)
app.include_router(admin.router)



@app.get("/health")
async def health():
    return {"status": "ok", "version": settings.APP_VERSION}
