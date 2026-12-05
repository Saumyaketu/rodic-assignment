from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://rodic:rodic_pass@localhost:5432/rodic_rag"
    jwt_secret: str = "rodic-rag-dev-secret-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7

    llm_provider: str = "ollama"  # ollama | gemini | openai
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    embedding_provider: str = "fastembed"  # fastembed | ollama | openai | test
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    ollama_embed_model: str = "nomic-embed-text"
    embedding_dim: int = 384

    upload_dir: str = str(Path(__file__).resolve().parents[2] / "storage" / "uploads")
    sample_data_dir: str = str(Path(__file__).resolve().parents[2] / "sample_data")
    auto_seed_sample_data: bool = True


settings = Settings()
