"""
config.py – CList Application Configuration
============================================
Yahan hum .env file ki saari settings ko load karte hain.

Pydantic BaseSettings kya karta hai?
  - .env file ko automatically parse karta hai.
  - Type checking karta hai (DB_PORT int hona chahiye, string nahi).
  - Missing required variables pe clear error deta hai.
"""

from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import Field
from functools import lru_cache


class Settings(BaseSettings):
    """
    Application-wide settings loaded from environment variables / .env file.
    
    @lru_cache (neeche dekho) ensures we only read .env ONCE,
    not on every function call.
    """

    # ── App ──────────────────────────────────────────────
    APP_NAME: str = "CList"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    # ── Database ─────────────────────────────────────────
    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_NAME: str = "clist_db"
    DB_SSL: Optional[bool] = None  # Auto-enabled for remote hosts (e.g. Aiven)

    # ── JWT ──────────────────────────────────────────────
    SECRET_KEY: str = Field(..., min_length=32)  # Required, min 32 chars
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # ── CORS ─────────────────────────────────────────────
    CORS_ORIGINS: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5174,http://127.0.0.1:5174,"
        "http://localhost:3000,http://127.0.0.1:3000,"
        "https://clist-platform.vercel.app"
    )

    # ── Platform APIs ────────────────────────────────────
    CF_API_BASE: str = "https://codeforces.com/api"
    LC_GRAPHQL_URL: str = "https://leetcode.com/graphql"
    CC_BASE_URL: str = "https://www.codechef.com"

    # ── Logging ──────────────────────────────────────────
    LOG_LEVEL: str = "INFO"

    @property
    def cors_origins_list(self) -> list[str]:
        """Convert comma-separated CORS_ORIGINS string to list."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",")]

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """
    Returns cached Settings instance.
    lru_cache = "Least Recently Used Cache"
    Pehli baar call hone pe .env read hoga, baad mein cached value milegi.
    """
    return Settings()


# Shortcut – import directly: from app.config import settings
settings = get_settings()

