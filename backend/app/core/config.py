from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(BASE_DIR / ".env"), str(BASE_DIR.parent / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ENVIRONMENT: str = "development"
    APP_NAME: str = "DataLens AI"
    API_PREFIX: str = "/api"
    CORS_ORIGINS: str = "http://localhost:3000,https://datalens-frontend-j38i.onrender.com"
    MAX_UPLOAD_SIZE_MB: int = 50
    LOCAL_DEV_MODE: bool = True
    APP_TIMEZONE: str = "Asia/Kolkata"
    REFERENCE_DATE: str = ""

    # Gemini
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_EMBEDDING_MODEL: str = "text-embedding-004"

    # Firebase
    FIREBASE_CREDENTIALS_PATH: str = ""
    FIREBASE_PROJECT_ID: str = ""

    # Cloudinary
    CLOUDINARY_CLOUD_NAME: str = ""
    CLOUDINARY_API_KEY: str = ""
    CLOUDINARY_API_SECRET: str = ""

    # Storage
    STORAGE_DIR: str = str(BASE_DIR / "storage")

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]
        if "https://datalens-frontend-j38i.onrender.com" not in origins:
            origins.append("https://datalens-frontend-j38i.onrender.com")
        return origins

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def gemini_configured(self) -> bool:
        key = self.GEMINI_API_KEY.strip()
        return bool(key and key != "your_gemini_api_key_here")

    @property
    def firebase_configured(self) -> bool:
        return bool(self.FIREBASE_CREDENTIALS_PATH.strip() or self.FIREBASE_PROJECT_ID.strip())

    @property
    def cloudinary_configured(self) -> bool:
        return bool(
            self.CLOUDINARY_CLOUD_NAME.strip()
            and self.CLOUDINARY_API_KEY.strip()
            and self.CLOUDINARY_API_SECRET.strip()
        )


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    Path(settings.STORAGE_DIR).mkdir(parents=True, exist_ok=True)
    Path(settings.STORAGE_DIR, "uploads").mkdir(parents=True, exist_ok=True)
    Path(settings.STORAGE_DIR, "cleaned").mkdir(parents=True, exist_ok=True)
    Path(settings.STORAGE_DIR, "reports").mkdir(parents=True, exist_ok=True)
    Path(settings.STORAGE_DIR, "db").mkdir(parents=True, exist_ok=True)
    Path(settings.STORAGE_DIR, "rag_index").mkdir(parents=True, exist_ok=True)
    return settings
