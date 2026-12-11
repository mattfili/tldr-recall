"""Application configuration.

pydantic-settings BaseSettings. Field names are the lowercased env-var names so they
map automatically (e.g. ``database_url`` <- ``DATABASE_URL``). Only backend keys from
spec §12.3 live here — the ``VITE_*`` keys are frontend-only and are intentionally absent.
"""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve the REPO-ROOT .env regardless of CWD. This file is backend/recall/config.py, so
# parents[2] is the repo root (the dir that holds .env). Every field keeps a default, so a
# missing .env (e.g. in CI) still loads cleanly.
_ENV_FILE = str(Path(__file__).resolve().parents[2] / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        extra="ignore",
        case_sensitive=False,
    )

    # ── Database ──
    database_url: str = "postgresql+psycopg://recall:recall@localhost:5432/recall"

    # ── Embeddings / rerank (pluggable) ──
    recall_embed_backend: str = "cloud"  # cloud | qwen
    recall_embed_model: str = "text-embedding-3-small"
    recall_embed_dim: int = 1536
    embedding_api_key: str | None = None
    recall_rerank_backend: str = "none"  # none | cloud | qwen
    rerank_api_key: str | None = None
    qwen_endpoint: str | None = None  # when backend=qwen (OpenAI-compatible URL)

    # ── Ingestion (your Gmail newsletters — the permanent source, ADR-0004) ──
    recall_ingest_source: str = "gmail_export"  # gmail_export | gmail (both = your Gmail folder)
    gmail_export_dir: str = "./samples"
    # Opt-in: your OWN read-only Gmail OAuth token JSON, supplied as an env secret so the
    # deployed API can pull without a committed file (ADR-0005). The OAuth *client secret*
    # never lands here — only the refresh token. Empty = the pull runs locally against
    # ~/.recall/ instead (the default no-creds-on-server posture).
    gmail_token_json: str | None = None

    # ── Live ingest scheduler (server-side, opt-in — ADR-0005; off by default) ──
    recall_scheduler_enabled: bool = False
    recall_sync_interval: str = "24h"  # 24h | 48h | 1w
    recall_sync_lookback: str = "1y"  # 3m | 1y | all
    recall_sync_exclude_editions: str = ""  # comma-separated edition keys (default: none = all)

    # ── MCP server (read-only agent access; opt-in over HTTP) ──
    # true = mount the FastMCP server at /mcp on this API (streamable HTTP). Needs the `mcp`
    # dependency group. `recall-mcp` (stdio) works regardless of this flag.
    recall_mcp_enabled: bool = False
    # Where the web app lives — MCP results and the "copy for agent" paste link back to it
    # using the shared URL grammar (recall/urlquery.py).
    recall_public_web_url: str = "http://localhost:5173"

    # ── Search tuning ──
    recall_search_rrf_k: int = 60
    recall_type_filter_mode: str = "auto"  # auto | soft | hard
    recall_type_boost_weight: float = 0.1

    # ── Auth / admin ──
    recall_admin_token: str | None = None
    # Reader accounts (auth/accounts.py). Sign-up is open unless an invite code is set here;
    # then creating an account requires it (signing in never does).
    recall_signup_code: str | None = None
    recall_session_days: int = 90

    # ── Product analytics (PostHog) — optional, no-op when unset ──
    recall_analytics_enabled: bool = False
    posthog_key: str | None = None  # optional server-side events
    posthog_host: str = "https://us.i.posthog.com"

    # ── CORS ──
    # Allowlist of browser origins permitted to call the API. Defaults cover the Vite
    # dev server, the Electron renderer (file:// origin), and webview hosts that send
    # the literal "null" origin for file-served pages (the Expo mobile shell's DOM
    # component in release builds). CORS is plumbing here, not security — the API is
    # public with stub auth; any non-browser client bypasses CORS entirely.
    cors_allow_origins: list[str] = [
        "http://localhost:5173",
        "file://",
        "null",
    ]
    # Optional regex for origins that can't be enumerated (e.g. the Expo dev server's
    # LAN-IP origin, http://192.168.x.x:8081). None = exact allowlist only.
    cors_allow_origin_regex: str | None = None

    @property
    def sync_exclude_editions(self) -> list[str]:
        """``RECALL_SYNC_EXCLUDE_EDITIONS`` parsed from its comma-separated form."""
        return [e.strip() for e in self.recall_sync_exclude_editions.split(",") if e.strip()]

    @property
    def embedder_name(self) -> str:
        """Configured embed model name, or 'unconfigured' if no backend is set.

        Used by /health. Does NOT instantiate an embedder (none exists yet — concrete
        backends land in #6).
        """
        if not self.recall_embed_backend or self.recall_embed_backend.lower() == "none":
            return "unconfigured"
        return self.recall_embed_model or "unconfigured"


def get_settings() -> Settings:
    return Settings()


settings = get_settings()
