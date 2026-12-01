"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    token: str
    base_url: str
    sqlite_path: str
    poll_timeout: int

    @classmethod
    def from_env(cls) -> "Config":
        token = os.environ.get("TELEGRAM_TOKEN", "").strip()
        if not token:
            raise ValueError("TELEGRAM_TOKEN is not set")

        base_url = (
            os.environ.get("TELEGRAM_BASE_URL", "https://api.telegram.org").strip().rstrip("/")
        )
        if not base_url:
            raise ValueError("TELEGRAM_BASE_URL is empty")

        try:
            poll_timeout = int(os.environ.get("POLL_TIMEOUT", "30"))
        except ValueError as error:
            raise ValueError("POLL_TIMEOUT must be an integer") from error
        if not 5 <= poll_timeout <= 60:
            raise ValueError("POLL_TIMEOUT must be between 5 and 60")

        return cls(
            token=token,
            base_url=base_url,
            sqlite_path=os.environ.get("SQLITE_PATH", "data/litcabinet.sqlite3"),
            poll_timeout=poll_timeout,
        )
