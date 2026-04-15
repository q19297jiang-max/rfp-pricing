"""Application configuration."""
import os
import tempfile
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional
from pathlib import Path


_BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _resolve_default_sqlite_path() -> Path:
    preferred = _BACKEND_ROOT / "rfp_pricing.db"
    preferred_parent = preferred.parent

    def _is_writable_directory(path: Path) -> bool:
        try:
            path.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=path, delete=True):
                pass
            return True
        except OSError:
            return False

    try:
        if _is_writable_directory(preferred_parent):
            return preferred
    except OSError:
        pass

    fallback_parent = Path(os.getenv("TMPDIR", "/tmp")) / "rfp-pricing-platform"
    fallback_parent.mkdir(parents=True, exist_ok=True)
    return fallback_parent / "rfp_pricing.db"


_DEFAULT_SQLITE_PATH = _resolve_default_sqlite_path()


class Settings(BaseSettings):
    """Application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore",  # Ignore extra environment variables
    )

    # Application
    APP_NAME: str = "RFP Pricing Platform"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True

    # Database
    DATABASE_URL: str = f"sqlite:///{_DEFAULT_SQLITE_PATH}"

    # Redis (optional for dev)
    REDIS_URL: Optional[str] = None

    # JWT — must be set via SECRET_KEY env var; no insecure default
    SECRET_KEY: str  # required — set in .env: SECRET_KEY=<openssl rand -hex 32>
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    # AWS
    AWS_REGION: str = "ap-southeast-1"
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    S3_BUCKET_NAME: str = "rfp-pricing-documents"

    # AWS Cognito (optional - for production)
    COGNITO_USER_POOL_ID: Optional[str] = None
    COGNITO_CLIENT_ID: Optional[str] = None

    # AI/ML
    BEDROCK_REGION: str = "us-east-1"
    BEDROCK_MODEL_ID: str = "anthropic.claude-3-opus-20240229"

    # Document parser configuration
    PARSER_MODE: str = "fallback"  # "local" or "fallback"
    PARSER_LOCAL_SKILL: Optional[str] = "app.local_skills.sample_skill"  # dotted module path for local parser

    # Celery / background job queue
    CELERY_BROKER_URL: Optional[str] = None
    CELERY_RESULT_BACKEND: Optional[str] = None
    CELERY_TASK_ALWAYS_EAGER: bool = False

    # CORS
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]
    
    # Chat service configuration
    CHAT_MODE: str = "local"  # "local" or "fallback"
    CHAT_LOCAL_SKILL: Optional[str] = "app.local_skills.sample_skill"  # dotted module path for local chat skill
    CHAT_LOCAL_SKILLS: Optional[str] = None  # comma-separated aliases/modules, e.g. "rfp=app.local_skills.rfp_skill,echo=app.local_skills.echo_skill"
    CHAT_LOCAL_SKILL_POLICY: str = "ai_preferred"  # "ai_required", "ai_preferred", or "skill_only"
    CHAT_FORCED_SKILL_POLICY: str = "ai_preferred"  # policy for explicit /skill <alias> invocations
    CHAT_AGENT_ENGINE: str = "llm"  # "deterministic" or "llm"
    CHAT_AGENT_LLM_PROVIDER: str = "openai"  # "bedrock", "ollama", or "openai"
    CHAT_AGENT_LLM_TEMPERATURE: float = 0.3
    CHAT_AGENT_LLM_MAX_TOKENS: int = 1024
    OLLAMA_BASE_URL: str = "http://localhost:4141"
    OLLAMA_MODEL: str = "gpt-4o"
    CHAT_RUNTIME_CONFIG_FILE: Optional[str] = None  # Optional JSON file for hot-reloadable chat/LLM config

    # Email / notification service
    # Leave SMTP_HOST unset (or empty) to run in "log-only" dev mode.
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM_EMAIL: str = "noreply@rfpplatform.com"
    SMTP_USE_TLS: bool = True

    # Frontend base URL used for deep-links in notification emails
    APP_BASE_URL: str = "http://localhost:5173"

settings = Settings()
