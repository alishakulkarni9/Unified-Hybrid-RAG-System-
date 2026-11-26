"""Central configuration loaded from the repo-root .env (never hard-code secrets)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
DATA_DIR = ROOT_DIR / "data"
GENERATED_DIR = DATA_DIR / "generated"
DOCS_DIR = GENERATED_DIR / "documents"
UPLOAD_DIR = DATA_DIR / "uploads"

load_dotenv(ROOT_DIR / ".env")


def _f(name: str, default: float) -> float:
    return float(os.getenv(name) or default)


def _i(name: str, default: int) -> int:
    return int(os.getenv(name) or default)


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL_ADMIN", ""))
    reader_role: str = "app_reader"
    sql_timeout_ms: int = field(default_factory=lambda: _i("SQL_STATEMENT_TIMEOUT_MS", 3000))
    sql_max_rows: int = field(default_factory=lambda: _i("SQL_MAX_ROWS", 200))
    sql_max_cost: float = field(default_factory=lambda: _f("SQL_MAX_PLAN_COST", 1_000_000))  # EXPLAIN cost guard
    sql_max_repairs: int = field(default_factory=lambda: _i("SQL_MAX_REPAIRS", 2))           # bounded self-correction

    llm_provider: str = field(default_factory=lambda: (os.getenv("LLM_PROVIDER") or "mock").lower())
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY") or os.getenv("LLM_API_KEY", ""))
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    groq_model: str = field(default_factory=lambda: os.getenv("GROQ_MODEL") or os.getenv("LLM_MODEL") or "openai/gpt-oss-120b")
    # second Groq model tried when the primary fails or hits its quota (separate per-model quota); "" disables it
    groq_fallback_model: str = field(default_factory=lambda: os.getenv("GROQ_FALLBACK_MODEL", "openai/gpt-oss-20b").strip())
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL") or "gemini-2.5-flash")

    embedding_model: str = field(default_factory=lambda: os.getenv("EMBEDDING_MODEL") or "BAAI/bge-small-en-v1.5")
    embedding_dim: int = 384
    top_k: int = field(default_factory=lambda: _i("RETRIEVAL_TOP_K", 8))
    rrf_k: int = field(default_factory=lambda: _i("RRF_K", 60))
    hyde_threshold: float = field(default_factory=lambda: _f("HYDE_CONFIDENCE_THRESHOLD", 0.62))
    relevance_threshold: float = field(default_factory=lambda: _f("RELEVANCE_THRESHOLD", 0.55))
    max_retries: int = field(default_factory=lambda: _i("MAX_RETRIES", 2))
    seed: int = field(default_factory=lambda: _i("SEED", 42))
    current_term: str = "Fall-2026"


settings = Settings()
