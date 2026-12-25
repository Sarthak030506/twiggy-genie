"""Environment-driven configuration. Values come from the environment or a local .env file."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Twiggy Genie"
    environment: str = "development"

    database_url: str = ""

    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_api_key: str = ""
    llm_model: str = "anthropic/claude-haiku-5.5"
    # OpenRouter tries this one when llm_model fails. Empty: no fallback.
    llm_fallback_model: str = "openai/gpt-6-luna"

    # Where Genie calls the Tools: this same server, over the network like any MCP Client.
    mcp_url: str = "http://127.0.0.1:8000/mcp"

    # How many times faster than real time an Order moves. 1 is real time.
    simulator_speed: int = Field(default=5, ge=1)

    # The hostnames /mcp answers to; any other gets a 421. ":*" means "with any port", and does not
    # match the name without one.
    mcp_allowed_hosts: list[str] = ["localhost", "localhost:*", "127.0.0.1", "127.0.0.1:*"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
