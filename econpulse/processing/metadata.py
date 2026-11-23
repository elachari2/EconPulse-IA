from __future__ import annotations
from pathlib import Path
import pandas as pd


DEFAULT_METADATA = {
    "AAPL": {"name": "Apple", "sector": "Technology", "industry": "Consumer Electronics"},
    "MSFT": {"name": "Microsoft", "sector": "Technology", "industry": "Software"},
    "GOOGL": {"name": "Alphabet", "sector": "Communication Services", "industry": "Internet Content"},
    "AMZN": {"name": "Amazon", "sector": "Consumer Cyclicals", "industry": "Internet Retail"},
    "NVDA": {"name": "NVIDIA", "sector": "Technology", "industry": "Semiconductors"},
    "TSLA": {"name": "Tesla", "sector": "Consumer Cyclicals", "industry": "Automobiles"},
}


def build_metadata(symbols: list[str]) -> pd.DataFrame:
    rows = []
    for symbol in symbols:
        normalized = str(symbol).strip().upper()
        known = DEFAULT_METADATA.get(normalized, {})
        rows.append({
            "symbol": normalized,
            "name": known.get("name", normalized),
            "sector": known.get("sector"),
            "industry": known.get("industry"),
        })
    return pd.DataFrame(rows)


def metadata_lookup(metadata: pd.DataFrame) -> dict[str, dict[str, object]]:
    """Return a symbol-keyed metadata mapping without mutating provider data."""
    return metadata.set_index("symbol").to_dict("index")


def load_companies_dataset(dataset_dir: str | Path) -> pd.DataFrame:
    csv_path = Path(dataset_dir) / "companies.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Company dataset not found: {csv_path}")
    frame = pd.read_csv(csv_path)
    return pd.DataFrame({
        "symbol": frame["ticker"].astype("string").str.strip().str.upper(),
        "name": frame["company_name"],
        "sector": frame["sector"],
        "industry": frame["industry"],
        "exchange": frame["exchange"],
        "country": frame["country"],
    })
