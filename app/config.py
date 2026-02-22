"""
Configuration management for the Invoice Parser API.

Uses pydantic-settings for type-safe environment variable handling.
"""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )
    
    # LLM Provider Configuration
    llm_provider: Literal["anthropic", "openai", "ollama"] = "anthropic"
    
    # Anthropic Configuration
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-4-20250514"
    
    # OpenAI Configuration
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    
    # Ollama Configuration
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llava"
    
    # Application Settings
    log_level: str = "INFO"
    max_file_size_mb: int = 10
    
    def get_max_file_size_bytes(self) -> int:
        """Convert max file size from MB to bytes."""
        return self.max_file_size_mb * 1024 * 1024
    
    def validate_provider_config(self) -> None:
        """Validate that required API keys are set for the chosen provider."""
        if self.llm_provider == "anthropic" and not self.anthropic_api_key:
            raise ValueError("ANTHROPIC_API_KEY is required when using Anthropic provider")
        if self.llm_provider == "openai" and not self.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required when using OpenAI provider")


@lru_cache
def get_settings() -> Settings:
    """
    Get cached application settings.
    
    Uses lru_cache to ensure settings are only loaded once.
    """
    return Settings()
