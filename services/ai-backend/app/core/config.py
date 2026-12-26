"""Ortam değişkeni tabanlı uygulama yapılandırması."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Uygulama çalışma zamanı ayarları.

    Eksik gizli anahtarlar başlangıcı engellemez; `SecretStr` kullanımı
    değerlerin log ve `repr()` çıktılarında sızmasını önler.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_version: str = "0.1.0"
    log_level: str = "INFO"
    cors_allowed_origins: str = "http://localhost:3000"

    # Zero-cost eğitim varsayılanları (ADR-011)
    default_llm_provider: str = "gemini"
    fallback_llm_provider: str = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434/v1"
    ollama_model: str = "qwen2.5:7b"

    # API hız sınırı (istek / dakika / kullanıcı)
    rate_limit_rpm: int = Field(default=30, ge=1)

    # Supabase Auth JWT doğrulama ve RLS tabanlı PostgREST erişimi
    # (URL ve publishable key istemci tarafı genel değerlerdir; service_role ASLA kullanılmaz)
    supabase_url: str | None = None
    supabase_publishable_key: str | None = None
    supabase_jwt_audience: str = "authenticated"

    # Opsiyonel gizli anahtarlar (yalnızca sunucu tarafı)
    google_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    supabase_secret_key: SecretStr | None = None
    supabase_service_role_key: SecretStr | None = None
    api_internal_secret: SecretStr | None = None

    @property
    def cors_origins_list(self) -> list[str]:
        """Virgülle ayrılmış CORS origin değerlerini temiz liste olarak döndürür."""
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Önbelleklenmiş uygulama ayarlarını döndürür."""
    return Settings()
