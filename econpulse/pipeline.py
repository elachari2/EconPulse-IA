from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Iterable

import pandas as pd

from .config import Settings
from .processing.cleaner import clean_news, clean_market
from .processing.deduplicator import deduplicate_news
from .processing.metadata import build_metadata, metadata_lookup, load_companies_dataset
from .providers.factory import create_market_provider, create_news_provider
from .storage import create_store

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("econpulse.pipeline")


class EconPulsePipeline:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings.from_env()
        self.news_provider = create_news_provider(self.settings)
        self.market_provider = create_market_provider(self.settings)
        self.store = create_store(self.settings)
        self.last_summary: dict[str, object] = {}

    def collect(
        self,
        universe: Iterable[str],
        start_date: date,
        end_date: date,
    ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        execution_time = datetime.now(timezone.utc)
        summary: dict[str, object] = {
            "executed_at": execution_time.isoformat(),
            "news_source": self.settings.news_provider,
            "market_source": self.settings.market_provider,
            "universe": [],
            "articles_retrieved": 0,
            "market_rows_retrieved": 0,
            "news_cleaned": 0,
            "market_cleaned": 0,
            "duplicates": 0,
            "rejected": 0,
            "stored": 0,
            "news_read": 0,
            "market_read": 0,
            "news_rejected": 0,
            "market_rejected": 0,
            "dataset_mode": (
                self.settings.dataset_mode
                if self.settings.news_provider in {"csv", "dataset"}
                else None
            ),
            "news_inserted_or_updated": 0,
            "market_inserted_or_updated": 0,
            "errors": [],
        }
        self.last_summary = summary

        try:
            symbols = [str(item).strip().upper() for item in universe if str(item).strip()]
            if not symbols:
                raise ValueError("Universe must contain at least one company or symbol")
            if "ALL" in symbols:
                if self.settings.news_provider in {"csv", "dataset"} or self.settings.market_provider in {"csv", "dataset"}:
                    company_data = load_companies_dataset(self.settings.dataset_dir)
                    symbols = company_data["symbol"].tolist()
                else:
                    symbols = []
            if not symbols:
                raise ValueError("Universe must contain at least one company or symbol")
            summary["universe"] = symbols

            logger.info("Step 1/6 - Loading metadata for %s symbols", len(symbols))
            if self.settings.news_provider in {"csv", "dataset"} or self.settings.market_provider in {"csv", "dataset"}:
                company_data = load_companies_dataset(self.settings.dataset_dir)
                known = company_data[company_data["symbol"].isin(symbols)]
                metadata = known if not known.empty else build_metadata(symbols)
                if len(metadata) < len(symbols):
                    fallback = build_metadata(
                        [symbol for symbol in symbols if symbol not in set(metadata["symbol"])]
                    )
                    metadata = pd.concat([metadata, fallback], ignore_index=True)
            else:
                metadata = build_metadata(symbols)
            lookup = metadata_lookup(metadata)
            if self.settings.news_provider in {"csv", "dataset"}:
                news_queries = symbols
            else:
                news_queries = [str(lookup.get(symbol, {}).get("name", symbol)) for symbol in symbols]

            logger.info("Step 2/6 - Collecting news and market data")
            raw_news = self.news_provider.fetch_news(news_queries, start_date, end_date)
            raw_market = self.market_provider.fetch_history(symbols, start_date, end_date)
            summary["news_read"] = len(raw_news)
            summary["market_read"] = len(raw_market)
            summary["articles_retrieved"] = len(raw_news)
            summary["market_rows_retrieved"] = len(raw_market)

            logger.info("Step 3/6 - Validating and cleaning collected data")
            cleaned_news = clean_news(raw_news)
            cleaned_market = clean_market(raw_market)
            known_symbols = set(symbols)
            for index, row in cleaned_market.iterrows():
                symbol = str(row.get("symbol") or "").strip().upper()
                if symbol and symbol not in known_symbols:
                    invalid_fields = [value for value in str(row.get("invalid_fields") or "").split(",") if value]
                    invalid_fields.append("unknown_symbol")
                    cleaned_market.at[index, "invalid_fields"] = ",".join(dict.fromkeys(invalid_fields))
                    cleaned_market.at[index, "quality_status"] = "invalid"

            known_names = {
                str(lookup.get(symbol, {}).get("name", symbol)).lower()
                for symbol in symbols
            }
            for index, row in cleaned_news.iterrows():
                haystack = " ".join(
                    str(row.get(field) or "")
                    for field in ("title", "description", "query")
                ).lower()
                query = str(row.get("query") or "").strip().lower()
                matches_known = (
                    query in {symbol.lower() for symbol in symbols}
                    or query in known_names
                    or any(
                        symbol.lower() in haystack or name in haystack
                        for symbol, name in (
                            (symbol, str(lookup.get(symbol, {}).get("name", symbol)).lower())
                            for symbol in symbols
                        )
                    )
                )
                if not matches_known:
                    invalid_fields = [value for value in str(row.get("invalid_fields") or "").split(",") if value]
                    invalid_fields.append("unknown_symbol")
                    cleaned_news.at[index, "invalid_fields"] = ",".join(dict.fromkeys(invalid_fields))
                    cleaned_news.at[index, "quality_status"] = "invalid"

            invalid_news = cleaned_news.loc[
                cleaned_news["quality_status"] != "valid"
            ].copy()
            invalid_market = cleaned_market.loc[
                cleaned_market["quality_status"] != "valid"
            ].copy()
            valid_news = cleaned_news.loc[cleaned_news["quality_status"] == "valid"].copy()
            valid_market = cleaned_market.loc[
                cleaned_market["quality_status"] == "valid"
            ].copy()

            market_before_dedup = len(valid_market)
            summary["news_cleaned"] = len(valid_news)
            summary["market_cleaned"] = len(valid_market)
            summary["rejected"] = (
                int((cleaned_news["quality_status"] != "valid").sum())
                + int((cleaned_market["quality_status"] != "valid").sum())
            )
            summary["news_rejected"] = int(
                (cleaned_news["quality_status"] != "valid").sum()
            )
            summary["market_rejected"] = int(
                (cleaned_market["quality_status"] != "valid").sum()
            )

            logger.info("Step 4/6 - Enriching and deduplicating data")
            news = deduplicate_news(valid_news, metadata, symbols)
            before_url_dedup = len(valid_news)
            news_duplicates = before_url_dedup - len(news)
            market = valid_market.drop_duplicates(subset=["symbol", "date", "interval"])
            market_duplicates = market_before_dedup - len(market)
            summary["duplicates"] = int(news_duplicates + market_duplicates)

            logger.info("Step 5/6 - Persisting raw and cleaned data")
            if hasattr(self.store, "begin"):
                self.store.begin()
            self.store.upsert_raw_news(raw_news)
            self.store.upsert_raw_market(raw_market)
            self.store.upsert_metadata(metadata)
            if hasattr(self.store, "upsert_quarantine"):
                quarantine_news = self.store.upsert_quarantine(
                    invalid_news,
                    "news",
                    self.settings.news_provider,
                )
                quarantine_market = self.store.upsert_quarantine(
                    invalid_market,
                    "market",
                    self.settings.market_provider,
                )
                summary["quarantined"] = quarantine_news + quarantine_market
            news_stored = self.store.upsert_news(news)
            market_stored = self.store.upsert_market(market)
            summary["stored"] = int(news_stored + market_stored)
            summary["news_inserted_or_updated"] = int(news_stored)
            summary["market_inserted_or_updated"] = int(market_stored)

            logger.info("Step 6/6 - Recording execution summary")
            self.store.upsert_execution(summary)
            if hasattr(self.store, "commit"):
                self.store.commit()
            logger.info("Execution summary: %s", summary)
            return news, market, metadata
        except Exception as exc:
            if hasattr(self.store, "rollback"):
                try:
                    self.store.rollback()
                except Exception:
                    logger.exception("Could not rollback the pipeline transaction")
            errors = summary["errors"]
            if isinstance(errors, list):
                errors.append(f"{type(exc).__name__}: {exc}")
            summary["errors"] = errors
            logger.exception("Pipeline failed: %s", exc)
            try:
                self.store.upsert_execution(summary)
            except Exception:
                logger.exception("Could not persist the failed execution summary")
            raise
