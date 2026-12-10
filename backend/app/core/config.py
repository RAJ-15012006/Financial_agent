from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR = DATA_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "AI FinanceOS"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    SECRET_KEY: str = "dev-secret-change-in-production-ai-financeos-2026"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 12

    # Defaults to local SQLite for zero-config startup; set to postgresql+psycopg2://... in production
    DATABASE_URL: str = f"sqlite:///{DATA_DIR / 'financeos.db'}"
    REDIS_URL: str = "redis://localhost:6379/0"

    # Optional external AI & integration keys (system runs in clearly labeled Sandbox Mode when unset)
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_VISION_MODEL: str = "gpt-4o-mini"
    GOOGLE_DOCAI_ENDPOINT: str = ""
    GOOGLE_DOCAI_ACCESS_TOKEN: str = ""

    EMAIL_PROVIDER_MODE: str = "sandbox"  # sandbox | live
    SENDGRID_API_KEY: str = ""
    EMAIL_FROM: str = "finance@ai-financeos.local"

    WHATSAPP_PROVIDER_MODE: str = "sandbox"  # sandbox | live
    WHATSAPP_ACCESS_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    WHATSAPP_API_VERSION: str = "v21.0"

    SMS_PROVIDER_MODE: str = "sandbox"
    BANKING_PROVIDER_MODE: str = "sandbox"
    AA_BASE_URL: str = ""
    AA_API_KEY: str = ""

    PAYMENT_GATEWAY_MODE: str = "sandbox"  # sandbox | live
    RAZORPAYX_KEY_ID: str = ""
    RAZORPAYX_KEY_SECRET: str = ""
    RAZORPAYX_ACCOUNT_NUMBER: str = ""

    ACCOUNTING_SYNC_MODE: str = "sandbox"
    ZOHO_BOOKS_ORG_ID: str = ""
    ZOHO_BOOKS_ACCESS_TOKEN: str = ""

    CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
