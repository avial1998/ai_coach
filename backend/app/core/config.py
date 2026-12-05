from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    db_url: str = "sqlite:///./ai_coach.db"
    ai_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"
    # Google AI Studio (Gemini free tier)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash"
    # Fitness provider: coros | mock (mock only via explicit opt-in/tests)
    coros_provider: str = "coros"
    coros_mcp_url: str = "https://mcpus.coros.com/mcp"
    coros_mcp_token: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
