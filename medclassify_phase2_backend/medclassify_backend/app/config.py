"""Runtime settings, read from environment variables (12-factor style)."""
from __future__ import annotations
import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _bool(v: str | None, default: bool | None = False):
    if v is None or v == "":
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # PostgreSQL in production, e.g. postgresql+psycopg://user:pass@host:5432/medclassify
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'medclassify.db'}"))
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("MEDCLASSIFY_DATA_DIR", BASE_DIR / "data")))
    # Comma-separated origins allowed to call the API from a browser (the Lovable app URL)
    cors_origins: list = field(default_factory=lambda: [o.strip() for o in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://localhost:3000,https://*.lovable.app,https://*.lovableproject.com").split(",") if o.strip()])
    # If set, every /api request except /api/health must send header X-API-Key with this value
    api_key: str | None = field(default_factory=lambda: os.getenv("API_KEY") or None)
    # "strict" (default) or "assisted" - see medclassify.engine
    policy: str = field(default_factory=lambda: os.getenv("DECISION_POLICY", "strict"))
    # None = dense retrieval if sentence-transformers is installed; false = TF-IDF only
    use_dense: bool | None = field(default_factory=lambda: _bool(os.getenv("USE_DENSE_RETRIEVAL"), None))
    # Optional LLM narrative (Anthropic). Off unless both are set.
    anthropic_api_key: str | None = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY") or None)
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "claude-sonnet-5-5"))


def get_settings() -> Settings:
    return Settings()
