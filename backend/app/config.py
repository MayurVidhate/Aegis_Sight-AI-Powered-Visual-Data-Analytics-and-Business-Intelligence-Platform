import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
RESULT_DIR = DATA_DIR / "results"
DOCUMENTS_DIR = DATA_DIR / "documents"
LOGOS_DIR = DATA_DIR / "logos"
MODELS_DIR = BASE_DIR / "models"
AGENT_DIR = DATA_DIR / "agent"
CHROMA_DIR = DATA_DIR / "chroma"
CACHE_DIR = DATA_DIR / ".cache"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SAFETY_", extra="ignore")

    app_name: str = "Visual Processing and Safety Detection"
    database_url: str = f"sqlite:///{(DATA_DIR / 'app.db').as_posix()}"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    max_upload_mb: int = 80
    max_document_mb: int = 25
    default_model_path: str = str(MODELS_DIR / "ppe.pt")
    public_media_prefix: str = "/media"
    secret_key: str = "dev-only-change-with-SAFETY_SECRET_KEY"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    chroma_dir: str = str(CHROMA_DIR)
    cache_dir: str = str(CACHE_DIR)
    auth_dev_reset: bool = True
    invitation_expire_hours: int = 72
    rate_limit_enabled: bool = True
    max_logo_mb: int = 2
    session_cookie_name: str = "aegis_session"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True
    supervisor_email: str = "safety-supervisor@aegis-sight.local"
    llm_api_key: str = ""
    llm_model: str = "gemini-1.5-flash"
    frontend_origin: str = "http://127.0.0.1:5173"

    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


settings = Settings()

# Ensure local writable caches for Matplotlib, Ultralytics, HuggingFace and PyTorch
os.environ.setdefault("MPLCONFIGDIR", str(DATA_DIR / ".mpl"))
os.environ.setdefault("YOLO_CONFIG_DIR", str(DATA_DIR / ".yolo"))
os.environ.setdefault("HF_HOME", settings.cache_dir)
os.environ.setdefault("SENTENCE_TRANSFORMERS_HOME", settings.cache_dir)
os.environ.setdefault("TORCH_HOME", settings.cache_dir)
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")


def ensure_directories() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)
    LOGOS_DIR.mkdir(parents=True, exist_ok=True)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    AGENT_DIR.mkdir(parents=True, exist_ok=True)
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    Path(settings.chroma_dir).mkdir(parents=True, exist_ok=True)
    Path(settings.cache_dir).mkdir(parents=True, exist_ok=True)
    (DATA_DIR / ".mpl").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / ".yolo").mkdir(parents=True, exist_ok=True)
