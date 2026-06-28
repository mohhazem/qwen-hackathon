from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    qwen_api_key: str = ""
    qwen_model: str = "qwen-plus"
    qwen_base_url: str = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"

    # Model tiering (Tier C): capable-but-cheap discussion, cheap deterministic actions.
    qwen_discussion_model: str = "qwen3-235b-a22b"
    qwen_action_model: str = "qwen-flash"

    # Resilience (Tier A).
    qwen_retry_max_attempts: int = 4
    qwen_breaker_threshold: int = 5
    qwen_breaker_cooldown: float = 45.0


settings = Settings()
