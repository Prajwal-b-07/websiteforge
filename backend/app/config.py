from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:password@localhost:5432/websiteforge"

    # JWT
    SECRET_KEY: str = "change-me-at-least-32-chars-long-secret-key"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Gemini AI (optional reasoning/planning provider)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-1.5-flash"

    # Ollama AI (primary local/remote code generation & editing provider)
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen2.5-coder:7b"
    OLLAMA_TIMEOUT: int = 180
    OLLAMA_API_KEY: str = ""

    # Multi-Provider AI Routing & Concurrency
    AI_DEFAULT_PROVIDER: str = "ollama"  # ollama | gemini
    AI_FALLBACK_PROVIDER: str = "gemini"  # gemini | ollama | none
    AI_MAX_CONCURRENT_GENERATIONS: int = 2
    AI_MAX_PROMPT_CHARS: int = 24000
    AI_MAX_OUTPUT_CHARS: int = 64000
    AI_ESCALATION_MAX_RETRIES: int = 1

    # Secret Encryption (AES-256-GCM master key for Gemini API keys)
    AI_ENCRYPTION_MASTER_KEY: str = ""
    AI_ENCRYPTION_PREVIOUS_KEY: str = ""
    AI_ENCRYPTION_KEY_VERSION: str = "v1"

    # Gemini Budget Controller Defaults
    AI_BUDGET_DEFAULT_DAILY_TOKENS: int = 250000
    AI_BUDGET_DEFAULT_MONTHLY_TOKENS: int = 5000000
    AI_MAX_GEMINI_CALLS_PER_GEN: int = 3
    AI_MAX_GEMINI_CALLS_PER_USER_DAILY: int = 25

    # App
    APP_NAME: str = "WebsiteForge API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"  # development | production
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Redis (shared rate limiting & persistent background job queue)
    REDIS_URL: str = ""
    JOB_MAX_RETRIES: int = 2

    # Shared AI Knowledge Base (RAG)
    EMBEDDING_PROVIDER: str = "auto"  # auto | gemini | local
    EMBEDDING_MODEL: str = "text-embedding-004"
    KNOWLEDGE_STORAGE_DIR: str = "storage/knowledge"
    KNOWLEDGE_CHUNK_SIZE: int = 800
    KNOWLEDGE_CHUNK_OVERLAP: int = 120
    KNOWLEDGE_MAX_FILE_MB: int = 20

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() == "production"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
