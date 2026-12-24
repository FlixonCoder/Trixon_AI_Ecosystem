"""Multi-provider factory for Trixon CLI."""

from __future__ import annotations

from trixon_cli.config import DEFAULT_MODELS, TrixonConfig
from trixon_cli.providers.anthropic_provider import AnthropicProvider
from trixon_cli.providers.base import BaseProvider, ProviderError
from trixon_cli.providers.gemini import GeminiProvider
from trixon_cli.providers.mock import MockProvider
from trixon_cli.providers.ollama import OllamaProvider
from trixon_cli.providers.openai_provider import OpenAIProvider


def create_provider(config: TrixonConfig, provider_name: str | None = None) -> BaseProvider:
    """Instantiate the selected AI provider adapter from runtime config."""
    name = (provider_name or config.resolve_provider()).lower().strip()
    model = config.model or DEFAULT_MODELS.get(name, "trixon-demo-v1")

    if name == "mock":
        return MockProvider(model=model)
    if name == "gemini":
        return GeminiProvider(api_key=config.gemini_api_key, model=model)
    if name == "openai":
        return OpenAIProvider(
            api_key=config.openai_api_key,
            model=model,
            base_url=config.openai_base_url,
        )
    if name == "anthropic":
        return AnthropicProvider(api_key=config.anthropic_api_key, model=model)
    if name == "ollama":
        return OllamaProvider(model=model, host=config.ollama_host)

    available = ", ".join(sorted(DEFAULT_MODELS.keys()))
    raise ProviderError(f"Unknown provider '{name}'. Choose one of: {available}")


__all__ = [
    "AnthropicProvider",
    "BaseProvider",
    "GeminiProvider",
    "MockProvider",
    "OllamaProvider",
    "OpenAIProvider",
    "ProviderError",
    "create_provider",
]
