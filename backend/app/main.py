import os
from pathlib import Path

# Ensure Matplotlib uses a local workspace cache folder
_data_dir = Path(__file__).resolve().parent.parent / "data"
os.environ.setdefault("MPLCONFIGDIR", str(_data_dir / ".mpl"))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import RESULT_DIR, ensure_directories, settings
from app.database import Base, SessionLocal, engine
from app.deps import get_detector
from app.routers import (
    agent,
    auth,
    dashboard,
    documents,
    jobs,
    reports,
    settings as settings_router,
    violations,
)
from app.services.storage import get_or_create_settings, seed_demo_user, seed_rules

ensure_directories()
Base.metadata.create_all(bind=engine)

with SessionLocal() as db:
    get_or_create_settings(db)
    seed_rules(db)
    seed_demo_user(db)

app = FastAPI(title=settings.app_name, version="1.0.0")
app.state.detector = get_detector()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(jobs.router)
app.include_router(violations.router)
app.include_router(reports.router)
app.include_router(settings_router.router)
app.include_router(documents.router)
app.include_router(agent.router)
app.mount(settings.public_media_prefix, StaticFiles(directory=str(RESULT_DIR)), name="media")


@app.get("/api/health")
def health():
    return {"status": "ok"}
