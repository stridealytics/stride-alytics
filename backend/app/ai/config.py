"""The AI layer's own settings, read from the same environment and .env files as the app."""

from __future__ import annotations

from pydantic_settings import BaseSettings


class AiSettings(BaseSettings):
    # Free key from https://aistudio.google.com. Unset = the AI layer is off.
    GEMINI_API_KEY: str | None = None
    AI_MODEL: str = "gemini-3.8-flash"
    AI_PAUSE_SECONDS: float = 6  # between requests, to stay inside the free rate limit

    model_config = {
        "env_file": (".env", ".env.local"),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


settings = AiSettings()
