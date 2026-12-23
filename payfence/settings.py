"""Settings, all from environment variables. See .env.example for what each one does."""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


def load_env() -> None:
    """Read .env, if there is one. Variables that are already set win."""
    load_dotenv(ROOT / ".env")


def _number(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "") or default)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///:memory:"
    secret: bytes = b"for tests only"
    study_code: str = ""
    admin_key: str = ""
    live_per_minute: int = 2
    live_per_day: int = 60
    ask_above: int = 2000
    websites: tuple[str, ...] = ()
    web_dir: Path = ROOT / "web" / "dist"

    @classmethod
    def from_env(cls) -> Settings:
        load_env()
        # Hosts give postgres:// addresses under this name.
        database = os.getenv("DATABASE_URL") or f"sqlite:///{ROOT / 'data' / 'payfence.db'}"
        # Without a fixed secret, payment passes and log seals stop verifying after a restart.
        secret = os.getenv("PAYFENCE_SECRET") or secrets.token_hex(32)
        return cls(
            database_url=database,
            secret=secret.encode(),
            study_code=os.getenv("STUDY_CODE", ""),
            admin_key=os.getenv("ADMIN_KEY", ""),
            live_per_minute=_number("LIVE_RUNS_PER_MINUTE", 2),
            live_per_day=_number("LIVE_RUNS_PER_DAY", 60),
            ask_above=_number("ASK_ABOVE", 2000),
            websites=tuple(filter(None, (a.strip().rstrip("/") for a in os.getenv("WEBSITES", "").split(",")))),
            web_dir=Path(os.getenv("WEB_DIR") or ROOT / "web" / "dist"),
        )
