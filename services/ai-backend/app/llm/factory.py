"""Ortam yapılandırmasından `LLMProvider` örneği üreten fabrika fonksiyonu."""

from app.core.config import Settings, get_settings
from app.llm.anthropic_provider import AnthropicProvider
from app.llm.base import LLMProvider, ProviderConfigError
from app.llm.gemini_provider import GeminiProvider
from app.llm.mock_provider import MockLLMProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.openai_provider import OpenAIProvider


def get_llm_provider(
    provider_name: str | None = None,
    settings: Settings | None = None,
) -> LLMProvider:
    """Seçilen sağlayıcı adına göre ilgili `LLMProvider` adaptörünü döndürür.

    Seçilmeyen sağlayıcıların eksik API anahtarları başlangıcı engellemez.
    Geçersiz sağlayıcı adı verildiğinde sessiz yedek geçiş yerine `ProviderConfigError` fırlatır.
    """
    resolved_settings = settings if settings is not None else get_settings()
    selected = (
        (provider_name if provider_name is not None else resolved_settings.default_llm_provider)
        .strip()
        .lower()
    )

    if selected == "mock":
        return MockLLMProvider()
    if selected == "gemini":
        return GeminiProvider(resolved_settings)
    if selected == "ollama":
        return OllamaProvider(resolved_settings)
    if selected == "openai":
        return OpenAIProvider(resolved_settings)
    if selected == "anthropic":
        return AnthropicProvider(resolved_settings)

    raise ProviderConfigError(
        f"Desteklenmeyen LLM sağlayıcı adı: '{selected}'. "
        "Geçerli değerler: gemini, ollama, mock, openai, anthropic."
    )
