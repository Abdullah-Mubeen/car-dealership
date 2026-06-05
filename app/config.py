from functools import lru_cache
from typing import Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # OpenAI
    openai_api_key: str
    embedding_model: str = "text-embedding-3-large"

    embedding_dimensions: int = 1024

    # Pinecone
    pinecone_api_key: str
    pinecone_index_name: str = "rag-scraper"
    pinecone_cloud: str = "aws"
    pinecone_region: str = "us-east-1"

    # Crawler
    max_crawl_depth: int = 5
    max_pages: int = 300
    crawl_concurrency: int = 5
    request_delay_ms: int = 300
    request_timeout_s: int = 15
    browser_concurrency: int = 3
    browser_networkidle_ms: int = 8000
    js_detect_min_chars: int = 400  # visible-text threshold below which browser is used

    # Chunking
    chunk_target_tokens: int = 450
    chunk_overlap_tokens: int = 50
    min_chunk_tokens: int = 40

    # Retrieval
    top_k_fetch: int = 20
    top_k_return: int = 6
    similarity_threshold: float = 0.35
    retrieval_max_tool_calls: int = 6

    # Supabase
    supabase_url: str
    supabase_anon_key: str
    supabase_service_key: str
    supabase_jwt_secret: Optional[str] = None  # optional: RS256 falls back to JWKS

    # WaSender (WhatsApp)
    wasender_pat: Optional[str] = None  # Personal Access Token — session management
    wasender_base_url: str = "https://www.wasenderapi.com/api"
    public_base_url: Optional[str] = None  # our public https base, for webhook registration

    # Autoflex (CRM / DMS — vehicle inventory knowledge base)
    # Per-dealership creds live in Vault in production; these .env values are the
    # default/test account used while building and for single-tenant test runs.
    autoflex_api_key: Optional[str] = None
    autoflex_username: Optional[str] = None
    autoflex_password: Optional[str] = None
    # Bootstrap base URL. The authoritative api_url is returned by /authenticate
    # (and /util/environment) and is used for all calls after login — never hardcode
    # the test '.work' host beyond this bootstrap value.
    autoflex_api_url: Optional[str] = None

    # App
    log_level: str = "INFO"

    model_config = {"env_file": ".env", "extra": "ignore"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
