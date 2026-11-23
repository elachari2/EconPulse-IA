from pathlib import Path

import pandas as pd


DATASET_DIR = (
    Path(__file__).resolve().parents[1] / "data" / "EconPulse_AI_Dataset"
)


def test_csv_dataset_schema_and_row_counts():
    companies = pd.read_csv(DATASET_DIR / "companies.csv")
    news = pd.read_csv(DATASET_DIR / "financial_news.csv")
    market = pd.read_csv(DATASET_DIR / "market_prices.csv")

    assert companies.shape == (10, 6)
    assert news.shape == (600, 11)
    assert market.shape == (2600, 7)
    assert not news.duplicated().any()
    assert not market.duplicated().any()


def test_csv_dataset_references_known_companies():
    companies = pd.read_csv(DATASET_DIR / "companies.csv")
    news = pd.read_csv(DATASET_DIR / "financial_news.csv")
    market = pd.read_csv(DATASET_DIR / "market_prices.csv")
    known = set(companies["ticker"])

    assert set(news["ticker"]).issubset(known)
    assert set(market["ticker"]).issubset(known)


def test_csv_dataset_has_no_missing_or_obvious_ohlcv_anomalies():
    news = pd.read_csv(DATASET_DIR / "financial_news.csv")
    market = pd.read_csv(DATASET_DIR / "market_prices.csv")

    assert news.isna().sum().sum() == 0
    assert market.isna().sum().sum() == 0
    assert not ((market[["open", "high", "low", "close"]] <= 0).any(axis=1)).any()
    assert not (market["high"] < market["low"]).any()
    assert not (market["volume"] < 0).any()
