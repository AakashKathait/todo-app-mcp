"""Application settings, loaded from the environment / .env file."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Database ----------------------------------------------------------
    # The default is the Supabase CLI local stack (`supabase start`).
    # For hosted Supabase: Project Settings -> Database -> Connection string -> URI.
    # Use the *Session* or *Transaction* pooler URI (port 5432 / 6543) and
    # swap the scheme for SQLAlchemy's async psycopg driver:
    #   postgresql+psycopg://postgres.<ref>:<password>@<host>:6543/postgres
    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@127.0.0.1:54322/postgres",
        description="SQLAlchemy async connection URL for the Supabase Postgres database.",
    )
    db_echo: bool = False

    # --- Auth (Supabase Auth; ADR 0001) ------------------------------------
    # Project URL — the local stack's by default. Access tokens are checked
    # against the signing keys it publishes, so no secret is needed for them.
    supabase_url: str = "http://127.0.0.1:54321"
    # Only for projects still on the legacy shared JWT secret (HS256 tokens).
    # Leave empty when the project uses signing keys.
    supabase_jwt_secret: str = ""
    # Server-side secret key (`supabase status` locally; Project Settings -> API
    # Keys when hosted). Used to broadcast change announcements and to send
    # invitation emails; leave empty to turn both off.
    supabase_secret_key: str = ""
    # When set, only this Supabase identity can create the first admin.
    bootstrap_admin_email: str = ""

    # --- Hosting -----------------------------------------------------------
    # Set true on a serverless platform (Vercel). Two things change:
    #   * connections are not pooled in-process — the platform runs many short
    #     lived instances, and each holding a pool exhausts Postgres;
    #   * the MCP transport goes stateless, because consecutive requests from
    #     one client are not guaranteed to reach the same instance.
    serverless: bool = False
    # Shared with Next.js. Only the in-browser sample board is available in this mode.
    next_public_guest_only: bool = False

    # --- HTTP --------------------------------------------------------------
    # NoDecode keeps pydantic-settings from running json.loads() on the raw
    # value, which is what lets `_split_csv` below accept a plain `a,b,c` list.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default=["http://localhost:3000", "http://127.0.0.1:3000"],
        description="Origins allowed to call the REST API from a browser.",
    )

    # --- MCP ---------------------------------------------------------------
    mcp_server_name: str = "task-manager"
    mcp_path: str = "/mcp"
    # The app's public origin, e.g. "https://tasks.example.com". It names the
    # MCP endpoint in the OAuth metadata Claude reads. Empty means work it out
    # from each request's (forwarded) Host header.
    public_url: str = ""
    # Host header values the MCP endpoint will accept, e.g.
    # "my-tunnel.ngrok.app,todo.example.com". Empty disables the check, which
    # is what you want while a tunnel URL keeps changing.
    mcp_allowed_hosts: Annotated[list[str], NoDecode] = Field(default_factory=list)

    @field_validator("database_url", mode="after")
    @classmethod
    def _normalise_driver(cls, value: str) -> str:
        """Accept the connection string Supabase gives you, unmodified.

        The dashboard hands out `postgresql://`, which SQLAlchemy resolves to
        psycopg2 — a driver this app doesn't install, because it's async and
        uses psycopg 3. Left alone that surfaces as ModuleNotFoundError at
        import time, which reads like a broken deployment rather than a typo.
        """
        url = value.strip()
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url

    @field_validator("cors_origins", "mcp_allowed_hosts", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        """Accept `a,b,c`, a JSON array, or an empty value from .env."""
        if not isinstance(value, str):
            return value

        stripped = value.strip()
        if not stripped:
            return []
        if stripped.startswith("["):
            return json.loads(stripped)
        return [item.strip() for item in stripped.split(",") if item.strip()]

    @property
    def uses_pgbouncer(self) -> bool:
        """Supabase's transaction pooler listens on 6543 and cannot prepare."""
        return ":6543" in self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
