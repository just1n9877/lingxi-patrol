import os
from pathlib import Path


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent.parent


def _default_db_url() -> str:
    db_path = _project_root() / "database" / "app.db"
    return f"sqlite:///{db_path.as_posix()}"


_DEFAULT_CORS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
    "http://localhost:5000",
    "http://127.0.0.1:5000",
]


def _parse_cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "").strip()
    if not raw:
        return list(_DEFAULT_CORS)
    extra = [x.strip() for x in raw.split(",") if x.strip()]
    merged = list(dict.fromkeys(_DEFAULT_CORS + extra))
    return merged


def _deepseek_api_url() -> str:
    explicit = os.getenv("DEEPSEEK_API_URL", "").strip()
    if explicit:
        return explicit
    base = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip().rstrip("/")
    return f"{base}/chat/completions"


class Settings:
    project_root: Path = _project_root()
    database_url: str = os.getenv("DATABASE_URL", "").strip() or _default_db_url()
    jwt_secret: str = os.getenv("JWT_SECRET", "dev-change-me-use-env-JWT_SECRET")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))
    uploads_dir: Path = _project_root() / "data" / "uploads" / "jobs"
    cors_allow_origins: list[str] = _parse_cors_origins()
    deepseek_api_key: str = os.getenv("DEEPSEEK_API_KEY", "").strip()
    deepseek_api_url: str = _deepseek_api_url()
    deepseek_model: str = os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip()
    deepseek_timeout_sec: float = float(os.getenv("DEEPSEEK_TIMEOUT_SEC", "30"))
    deepseek_temperature: float = float(os.getenv("DEEPSEEK_TEMPERATURE", "0.3"))
    ai_provider: str = os.getenv("AI_PROVIDER", "auto").strip().lower()
    ai_analysis_mode: str = os.getenv("AI_ANALYSIS_MODE", "auto").strip().lower()
    volcengine_api_key: str = (
        os.getenv("VOLCENGINE_ARK_API_KEY", "").strip()
        or os.getenv("ARK_API_KEY", "").strip()
        or os.getenv("DOUBAO_API_KEY", "").strip()
    )
    volcengine_api_url: str = os.getenv(
        "VOLCENGINE_ARK_API_URL",
        "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
    ).strip()
    volcengine_model: str = os.getenv("VOLCENGINE_ARK_MODEL", "doubao-1-5-lite-32k-250115").strip()
    ark_api_key: str = volcengine_api_key
    ark_base_url: str = os.getenv("ARK_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3").strip().rstrip("/")
    ark_vision_model: str = os.getenv("ARK_VISION_MODEL", os.getenv("VOLCENGINE_ARK_MODEL", "")).strip()
    ark_text_model: str = os.getenv("ARK_TEXT_MODEL", volcengine_model).strip()
    openai_compatible_api_key: str = os.getenv("OPENAI_COMPATIBLE_API_KEY", "").strip()
    openai_compatible_base_url: str = os.getenv("OPENAI_COMPATIBLE_BASE_URL", "").strip().rstrip("/")
    openai_compatible_vision_model: str = os.getenv("OPENAI_COMPATIBLE_VISION_MODEL", "").strip()
    multimodal_enable: bool = os.getenv("MULTIMODAL_ENABLE", "true").strip().lower() not in {"0", "false", "no"}
    multimodal_analysis_timeout_seconds: float = float(os.getenv("MULTIMODAL_ANALYSIS_TIMEOUT_SECONDS", "20"))
    multimodal_max_images: int = int(os.getenv("MULTIMODAL_MAX_IMAGES", "3"))
    multimodal_image_max_size_mb: float = float(os.getenv("MULTIMODAL_IMAGE_MAX_SIZE_MB", "5"))
    mediamtx_enabled: bool = os.getenv("MEDIAMTX_ENABLED", "true").strip().lower() not in {"0", "false", "no"}
    mediamtx_api_url: str = os.getenv("MEDIAMTX_API_URL", "http://127.0.0.1:9997").strip().rstrip("/")
    mediamtx_public_webrtc_url: str = os.getenv(
        "MEDIAMTX_PUBLIC_WEBRTC_URL",
        "http://127.0.0.1:8889",
    ).strip().rstrip("/")
    mediamtx_timeout_sec: float = float(os.getenv("MEDIAMTX_TIMEOUT_SEC", "5"))
    app_public_url: str = os.getenv("APP_PUBLIC_URL", "http://127.0.0.1:3000").strip().rstrip("/")
    smtp_host: str = os.getenv("SMTP_HOST", "").strip()
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_username: str = os.getenv("SMTP_USERNAME", "").strip()
    smtp_password: str = os.getenv("SMTP_PASSWORD", "").strip()
    smtp_from_email: str = os.getenv("SMTP_FROM_EMAIL", "").strip() or smtp_username
    smtp_use_tls: bool = os.getenv("SMTP_USE_TLS", "true").strip().lower() not in {"0", "false", "no"}


settings = Settings()
