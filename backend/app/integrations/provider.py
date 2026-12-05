"""Provider factories — the only place concrete providers are chosen.

Swapping Ollama -> Claude/OpenAI or mock -> real Coros is a config change,
never a business-logic change.
"""

from app.core.config import get_settings
from app.integrations.coros.mock import MockFitnessProvider
from app.integrations.fitness import FitnessProvider


def get_fitness_provider() -> FitnessProvider:
    settings = get_settings()
    provider = getattr(settings, "coros_provider", "mock")
    if provider == "mock":
        return MockFitnessProvider()
    if provider == "coros":
        from app.integrations.coros.mcp_adapter import CorosMcpAdapter

        return CorosMcpAdapter(token=settings.coros_mcp_token or None)
    raise ValueError(f"Unknown fitness provider: {provider}")


def get_ai_service():
    settings = get_settings()
    provider = settings.ai_provider
    if provider == "mock":
        from app.ai.mock import MockAIService

        return MockAIService()
    if provider == "ollama":
        from app.ai.ollama import OllamaAIService

        return OllamaAIService()
    if provider == "gemini":
        from app.ai.gemini import GeminiAIService

        return GeminiAIService()
    if provider in ("claude", "openai"):
        from app.ai.stubs import UnimplementedAIService

        return UnimplementedAIService(provider)
    raise ValueError(f"Unknown AI provider: {provider}")
