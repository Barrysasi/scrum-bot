# backend/app/config.py

import os
from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    # ── App ──────────────────────────────────────────────────
    app_name: str = "Scrum Agentic Chatbot"
    app_env: str = "development"
    debug: str = "true"

    # ── Security ─────────────────────────────────────────────
    secret_key: str = "change-me-in-production"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440  # 24 hours

    # ── Database ─────────────────────────────────────────────
    database_url: str = "sqlite+aiosqlite:///./scrumbot.db"
    # ── Supabase (optional) ──────────────────────────────────
    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    supabase_service_key: str | None = None

    # ── Primary AI: Google Gemini ────────────────────────────
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"

    # ── Fallback AI: OpenRouter ──────────────────────────────
    openrouter_api_key: str | None = None
    openrouter_model: str | None = None
    openrouter_base_url: str | None = None

    # ── CORS ─────────────────────────────────────────────────
    allowed_origins: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173,http://127.0.0.1:3000,http://localhost:8000,http://127.0.0.1:8000"

    # ── Computed Properties ───────────────────────────────────
    @property
    def origins_list(self) -> list[str]:
        """Split the comma-separated CORS string into a list."""
        return [o.strip() for o in self.allowed_origins.split(",")]

    @property
    def jira_enabled(self) -> bool:
        """True only if all three Jira credentials are present."""
        return bool(
            getattr(self, "jira_domain", None)
            and getattr(self, "jira_email", None)
            and getattr(self, "jira_api_token", None)
        )

    @property
    def gemini_enabled(self) -> bool:
        """True if Gemini API key is configured."""
        return bool(self.gemini_api_key)

    @property
    def debug_enabled(self) -> bool:
        """Normalize debug-like values from env vars into a real bool."""
        value = str(self.debug).strip().lower()
        return value in {"1", "true", "yes", "on", "debug"}

    @property
    def openrouter_enabled(self) -> bool:
        """True if OpenRouter API key is configured."""
        return bool(self.openrouter_api_key)

    @property
    def any_ai_enabled(self) -> bool:
        """True if at least one AI provider is available."""
        return self.gemini_enabled or self.openrouter_enabled

    class Config:
        env_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
        env_file_encoding = "utf-8"
        extra = "ignore"  # ignore unknown .env variables


@lru_cache()
def get_settings() -> Settings:
    """
    Returns a cached Settings instance.
    lru_cache means this function runs ONCE and reuses the result.
    This avoids re-reading the .env file on every request.
    """
    return Settings()


# Module-level singleton — import this anywhere
settings = get_settings()
