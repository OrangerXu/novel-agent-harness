from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # LLM
    openai_api_key: Optional[str] = None
    openai_base_url: str = "https://api.openai.com/v1"
    local_llm_url: Optional[str] = None
    local_llm_model: Optional[str] = None
    default_llm_model: str = "gpt-4o-mini"

    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "password"

    # Vector Store
    chroma_persist_dir: str = "./chroma_data"

    # App
    max_concurrent_agents: int = 10
    token_rate_limit: int = 100000
    debug: bool = False


settings = Settings()
