from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()


@dataclass(frozen=True)
class Settings:
    news_provider: str = "mock"
    market_provider: str = "mock"
    newsapi_api_key: str | None = None
    finnhub_api_key: str | None = None
    timeout_seconds: float = 15.0
    max_retries: int = 3
    database_path: Path = Path("data/econpulse.db")
    database_url: str | None = None
    dataset_dir: Path = Path("data/EconPulse_AI_Dataset")
    dataset_mode: str = "FULL"
    dataset_sample_size: int = 100

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            news_provider=os.getenv("ECONPULSE_NEWS_PROVIDER", "mock").lower(),
            market_provider=os.getenv("ECONPULSE_MARKET_PROVIDER", "mock").lower(),
            newsapi_api_key=os.getenv("ECONPULSE_NEWSAPI_API_KEY"),
            finnhub_api_key=os.getenv("ECONPULSE_FINNHUB_API_KEY"),
            timeout_seconds=float(os.getenv("ECONPULSE_TIMEOUT_SECONDS", "15")),
            max_retries=int(os.getenv("ECONPULSE_MAX_RETRIES", "3")),
            database_path=Path(os.getenv("ECONPULSE_DATABASE_PATH", "data/econpulse.db")),
            database_url=os.getenv("ECONPULSE_DATABASE_URL"),
            dataset_dir=Path(
                os.getenv("ECONPULSE_DATASET_DIR", "data/EconPulse_AI_Dataset")
            ),
            dataset_mode=os.getenv("ECONPULSE_DATASET_MODE", "FULL").upper(),
            dataset_sample_size=int(os.getenv("ECONPULSE_DATASET_SAMPLE_SIZE", "100")),
        )


def utc_date(value: date | str) -> str:
    if isinstance(value, date):
        return value.isoformat()
    return str(value)
