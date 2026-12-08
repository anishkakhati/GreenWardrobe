"""Application configuration settings using Pydantic Settings.

Manages all environment variables, CORS settings, upload limits,
and external AI service configurations.
"""

from typing import Any, List, Union
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Core settings for GreenWardrobe backend."""

    # Project metadata
    PROJECT_NAME: str = "GreenWardrobe API"
    VERSION: str = "1.0.0"
    DESCRIPTION: str = "AI-powered garment environmental analysis platform"
    API_V1_STR: str = "/api/v1"

    # Environment
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # CORS configuration
    # Can be provided in .env as comma-separated string or JSON list
    ALLOWED_ORIGINS: Union[List[str], str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # File upload limits
    MAX_UPLOAD_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB
    ALLOWED_IMAGE_FORMATS: List[str] = ["JPEG", "PNG", "WEBP"]
    MAX_IMAGE_PIXELS: int = 25_000_000  # 25 MP decompression bomb limit
    MAX_IMAGE_DIMENSION: int = 8192     # Max width or height in pixels

    # Google Gemini API configuration
    GEMINI_API_KEY: str = Field(
        default="",
        description="Google Gemini API key obtained from Google AI Studio"
    )
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_TIMEOUT_SECONDS: int = 12

    # OCR model weights
    # When false (default) EasyOCR only runs if its weights already exist in
    # ~/.EasyOCR/model, so a user request never triggers a large download.
    # Set to true on a fresh host (e.g. a new Render instance) to let the first
    # initialization fetch craft_mlt_25k.pth and english_g2.pth.
    OCR_ALLOW_MODEL_DOWNLOAD: bool = False

    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @field_validator("ALLOWED_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Any) -> List[str]:
        """Parse comma-separated strings or preserve list format."""
        defaults = [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
        if isinstance(v, str):
            v_clean = v.strip()
            if not v_clean:
                return defaults
            if v_clean.startswith("[") and v_clean.endswith("]"):
                import json
                try:
                    res = json.loads(v_clean)
                    if isinstance(res, list) and res:
                        return res
                except Exception:
                    pass
            origins = [origin.strip() for origin in v_clean.split(",") if origin.strip()]
            return origins if origins else defaults
        elif isinstance(v, list) and v:
            return v
        return defaults

    @property
    def is_production(self) -> bool:
        """Helper to determine whether running in production mode."""
        return self.ENVIRONMENT.lower() == "production"


# Singleton instance for application-wide access
settings = Settings()
