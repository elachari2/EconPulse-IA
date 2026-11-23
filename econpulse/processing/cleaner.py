from __future__ import annotations

import html
import re
from datetime import timezone
from urllib.parse import urlparse

import pandas as pd


def clean_text(value: object) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = html.unescape(str(value))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def is_valid_url(value: object) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def clean_news(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        result = frame.copy()
        result["invalid_fields"] = pd.Series(dtype="string")
        result["quality_status"] = pd.Series(dtype="string")
        return result
    result = frame.copy()
    for column in ("title", "description", "content", "source", "author", "query"):
        if column in result:
            result[column] = result[column].map(clean_text)
    if "url" in result:
        result["url"] = result["url"].map(lambda value: clean_text(value))
    else:
        result["url"] = None
    result["published_at"] = pd.to_datetime(result["published_at"], utc=True, errors="coerce")
    result["collected_at"] = pd.Timestamp.now(tz=timezone.utc)
    result["article_id"] = result.apply(
        lambda row: row.get("provider_id") if row.get("provider_id") is not None else row.get("url"),
        axis=1,
    )
    result["invalid_fields"] = result.apply(
        lambda row: ",".join(
            field
            for field, valid in (
                ("title", bool(row.get("title"))),
                ("url", is_valid_url(row.get("url"))),
                ("published_at", pd.notna(row.get("published_at"))),
            )
            if not valid
        ) or None,
        axis=1,
    )
    result["quality_status"] = result["invalid_fields"].map(
        lambda value: "invalid" if value else "valid"
    )
    return result.drop_duplicates(subset=["url"])


def clean_market(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        result = frame.copy()
        result["invalid_fields"] = pd.Series(dtype="string")
        result["quality_status"] = pd.Series(dtype="string")
        return result
    result = frame.copy()
    result["symbol"] = result["symbol"].astype("string").str.strip().str.upper()
    result["date"] = pd.to_datetime(result["date"], utc=True, errors="coerce")
    for column in ("open", "high", "low", "close", "adj_close", "volume"):
        if column in result:
            result[column] = pd.to_numeric(result[column], errors="coerce")
    for column in ("open", "high", "low", "close"):
        if column not in result:
            result[column] = pd.Series(dtype="float64")
    if "adj_close" not in result:
        result["adj_close"] = pd.Series(dtype="float64")
    if "volume" not in result:
        result["volume"] = pd.Series(dtype="float64")
    if "interval" not in result:
        result["interval"] = "1d"
    result["collected_at"] = pd.Timestamp.now(tz=timezone.utc)
    result["source"] = result.get("source", "unknown")
    result["price_adjusted"] = result["adj_close"].notna()

    invalid_fields = []
    quality_statuses = []
    for _, row in result.iterrows():
        invalid = []
        if not row["symbol"]:
            invalid.append("symbol")
        if pd.isna(row["date"]):
            invalid.append("date")
        if pd.isna(row["close"]):
            invalid.append("close")
        for column in ("open", "high", "low", "close"):
            value = row[column]
            if pd.notna(value) and value <= 0:
                invalid.append(f"{column}_non_positive")
        high, low = row["high"], row["low"]
        if pd.notna(high) and pd.notna(low) and high < low:
            invalid.append("high_below_low")
        open_value, close_value = row["open"], row["close"]
        if pd.notna(high) and pd.notna(open_value) and high < open_value:
            invalid.append("high_below_open")
        if pd.notna(high) and pd.notna(close_value) and high < close_value:
            invalid.append("high_below_close")
        if pd.notna(low) and pd.notna(open_value) and low > open_value:
            invalid.append("low_above_open")
        if pd.notna(low) and pd.notna(close_value) and low > close_value:
            invalid.append("low_above_close")
        if pd.notna(row["volume"]) and row["volume"] < 0:
            invalid.append("negative_volume")
        invalid_fields.append(",".join(invalid) or None)
        quality_statuses.append("invalid" if invalid else "valid")
    result["invalid_fields"] = invalid_fields
    result["quality_status"] = quality_statuses

    return result.drop_duplicates(
        subset=["symbol", "date", "interval"]
    )
