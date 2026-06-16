"""Application configuration using pydantic-settings."""

from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "Algorithm Learning System"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = True

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./als.db"
    DATABASE_PATH: Path = Path("./als.db")

    # API Keys for LLM Providers
    GEMINI_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""

    # API Key placeholder (single-user, simple token)
    API_TOKEN: str = "dev-token-change-me"

    # Quiz pass threshold (fraction, e.g. 0.6 = 60%)
    QUIZ_PASS_THRESHOLD: float = 0.6

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
