"""AI service configuration for omlx LLM inference."""
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional


class AISettings(BaseSettings):
    """AI service configuration using local omlx inference."""

    # LLM API configuration (omlx - OpenAI-compatible local inference)
    base_url: str = "http://127.0.0.1:8000/v1"
    api_key: str = "omlx-39du2uis9ds9q8iq"
    model: str = "omlx"
    request_timeout: int = 60  # seconds

    # AI feature flags
    enable_project_prediction: bool = True
    enable_requirement_extraction: bool = True
    enable_quote_analysis: bool = True

    # Model parameters
    temperature: float = 0.2  # Lower for more deterministic output
    max_tokens: int = 2000

    # Fallback to rule-based if LLM fails
    fallback_to_rules: bool = True

    # Resource limits
    max_concurrent_requests: int = 3
    request_queue_size: int = 10

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
        env_prefix="AI_",
        extra="ignore",  # Ignore extra environment variables
    )


# Singleton instance
ai_settings = AISettings()
