from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Iterable

import pandas as pd

from .base import MarketDataProvider


COLUMNS = [
    "symbol",
    "date",
    "open",
    "high",
    "low",
    "close",
    "adj_close",
    "volume",
    "interval",
]


class CSVMarketDataProvider(MarketDataProvider):
    def __init__(
        self,
        dataset_dir: str | Path,
        mode: str = "FULL",
        sample_size: int = 100,
    ):
        self.dataset_dir = Path(dataset_dir)
        self.mode = mode.upper()
        self.sample_size = sample_size

    def fetch_history(
        self,
        symbols: Iterable[str],
        start_date: date,
        end_date: date,
        interval: str = "1d",
    ) -> pd.DataFrame:
        csv_path = self.dataset_dir / "market_prices.csv"
        if not csv_path.exists():
            raise FileNotFoundError(f"Dataset not found: {csv_path}")
        frame = pd.read_csv(csv_path)
        normalized_symbols = {str(symbol).strip().upper() for symbol in symbols}
        if "ALL" not in normalized_symbols:
            frame = frame[
                frame["ticker"].astype("string").str.upper().isin(normalized_symbols)
            ].copy()
        frame["date"] = pd.to_datetime(frame["date"], utc=True, errors="coerce")
        frame = frame[
            (frame["date"] >= pd.Timestamp(start_date, tz="UTC"))
            & (frame["date"] <= pd.Timestamp(end_date, tz="UTC"))
        ]
        if self.mode == "SAMPLE":
            frame = frame.head(max(self.sample_size, 1))
        return pd.DataFrame({
            "symbol": frame["ticker"].astype("string").str.upper(),
            "date": frame["date"].dt.strftime("%Y-%m-%dT00:00:00Z"),
            "open": frame["open"],
            "high": frame["high"],
            "low": frame["low"],
            "close": frame["close"],
            "adj_close": frame["close"],
            "volume": frame["volume"],
            "interval": interval,
            "source": "EcoPulse_AI_Dataset",
        })


class YFinanceMarketProvider(MarketDataProvider):
    def fetch_history(
        self,
        symbols: Iterable[str],
        start_date: date,
        end_date: date,
        interval: str = "1d",
    ) -> pd.DataFrame:
        try:
            import yfinance as yf
        except ImportError as exc:
            raise RuntimeError(
                "yfinance is not installed. Install econpulse-ai[yfinance] "
                "or use ECONPULSE_MARKET_PROVIDER=mock."
            ) from exc

        rows: list[dict] = []
        for symbol in symbols:
            history = yf.Ticker(symbol).history(
                start=start_date.isoformat(),
                end=end_date.isoformat(),
                interval=interval,
                auto_adjust=False,
            )
            if history.empty:
                continue
            history = history.reset_index()
            for record in history.to_dict("records"):
                timestamp = record.get("Date") or record.get("Datetime")
                rows.append({
                    "symbol": symbol.upper(),
                    "date": timestamp.isoformat() if hasattr(timestamp, "isoformat") else str(timestamp),
                    "open": record.get("Open"),
                    "high": record.get("High"),
                    "low": record.get("Low"),
                    "close": record.get("Close"),
                    "adj_close": record.get("Adj Close"),
                    "volume": record.get("Volume"),
                    "interval": interval,
                })
        return pd.DataFrame(rows, columns=COLUMNS)
