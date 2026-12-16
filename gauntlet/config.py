"""Runtime settings, loaded from environment variables (and an optional .env file)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:  # python-dotenv is optional at runtime
    from dotenv import load_dotenv
except Exception:  # pragma: no cover
    load_dotenv = None

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_min_interval: float = 4.0
    db_path: str = str(ROOT / "data" / "gauntlet.db")
    sim_delay: float = 0.35
    max_attempts: int = 40

    @property
    def live_available(self) -> bool:
        return bool(self.gemini_api_key)


def _f(name, default):
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return float(default)


def load_settings() -> Settings:
    if load_dotenv:
        load_dotenv(ROOT / ".env")
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    return Settings(
        gemini_api_key=key.strip(),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
        gemini_base_url=os.environ.get(
            "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
        ).rstrip("/"),
        gemini_min_interval=_f("GEMINI_MIN_INTERVAL", 4.0),
        db_path=os.environ.get("GAUNTLET_DB", str(ROOT / "data" / "gauntlet.db")),
        sim_delay=_f("GAUNTLET_SIM_DELAY", 0.35),
        max_attempts=int(_f("GAUNTLET_MAX_ATTEMPTS", 40)),
    )
