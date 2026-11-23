from __future__ import annotations

import sqlite3
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


class SQLiteStore:
    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._create_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.database_path)

    def _create_schema(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS executions (
                    execution_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    executed_at TEXT,
                    news_source TEXT,
                    market_source TEXT,
                    universe TEXT,
                    articles_retrieved INTEGER,
                    market_rows_retrieved INTEGER,
                    news_cleaned INTEGER,
                    market_cleaned INTEGER,
                    duplicates INTEGER,
                    rejected INTEGER,
                    stored INTEGER,
                    errors TEXT
                );
                CREATE TABLE IF NOT EXISTS raw_news (
                    raw_key TEXT PRIMARY KEY,
                    payload TEXT,
                    collected_at TEXT
                );
                CREATE TABLE IF NOT EXISTS raw_market (
                    raw_key TEXT PRIMARY KEY,
                    payload TEXT,
                    collected_at TEXT
                );
                CREATE TABLE IF NOT EXISTS metadata (
                    symbol TEXT PRIMARY KEY,
                    name TEXT,
                    sector TEXT,
                    industry TEXT
                );
                CREATE TABLE IF NOT EXISTS news (
                    fingerprint TEXT PRIMARY KEY,
                    provider_id TEXT,
                    title TEXT,
                    description TEXT,
                    content TEXT,
                    url TEXT,
                    image_url TEXT,
                    source TEXT,
                    author TEXT,
                    published_at TEXT,
                    query TEXT,
                    symbol TEXT,
                    sector TEXT,
                    industry TEXT,
                    market TEXT,
                    article_id TEXT,
                    collected_at TEXT,
                    quality_status TEXT,
                    invalid_fields TEXT
                );
                CREATE TABLE IF NOT EXISTS market (
                    symbol TEXT,
                    date TEXT,
                    interval TEXT,
                    open REAL,
                    high REAL,
                    low REAL,
                    close REAL,
                    adj_close REAL,
                    volume REAL,
                    source TEXT,
                    collected_at TEXT,
                    price_adjusted INTEGER,
                    quality_status TEXT,
                    invalid_fields TEXT,
                    PRIMARY KEY (symbol, date, interval)
                );
                """
            )
            self._ensure_column(connection, "news", "market", "TEXT")
            self._ensure_column(connection, "news", "article_id", "TEXT")
            self._ensure_column(connection, "news", "collected_at", "TEXT")
            self._ensure_column(connection, "news", "quality_status", "TEXT")
            self._ensure_column(connection, "news", "invalid_fields", "TEXT")
            self._ensure_column(connection, "market", "source", "TEXT")
            self._ensure_column(connection, "market", "collected_at", "TEXT")
            self._ensure_column(connection, "market", "price_adjusted", "INTEGER")
            self._ensure_column(connection, "market", "quality_status", "TEXT")
            self._ensure_column(connection, "market", "invalid_fields", "TEXT")
            self._ensure_raw_key(connection, "raw_news")
            self._ensure_raw_key(connection, "raw_market")

    @staticmethod
    def _ensure_column(
        connection: sqlite3.Connection,
        table: str,
        column: str,
        column_type: str,
    ) -> None:
        columns = {
            row[1]
            for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if column not in columns:
            connection.execute(
                f"ALTER TABLE {table} ADD COLUMN {column} {column_type}"
            )

    @staticmethod
    def _ensure_raw_key(connection: sqlite3.Connection, table: str) -> None:
        columns = {
            row[1]
            for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if "raw_key" not in columns:
            connection.execute(f"ALTER TABLE {table} ADD COLUMN raw_key TEXT")
        connection.execute(
            f"CREATE UNIQUE INDEX IF NOT EXISTS idx_{table}_raw_key "
            f"ON {table}(raw_key)"
        )

    def upsert_raw_news(self, frame: pd.DataFrame) -> None:
        self._upsert_raw("raw_news", frame)

    def upsert_raw_market(self, frame: pd.DataFrame) -> None:
        self._upsert_raw("raw_market", frame)

    def _upsert_raw(self, table: str, frame: pd.DataFrame) -> None:
        if frame.empty:
            return
        collected_at = datetime.now(timezone.utc).isoformat()
        records = [
            (
                hashlib.sha256(
                    json.dumps(row, sort_keys=True, default=str).encode("utf-8")
                ).hexdigest(),
                json.dumps(row, sort_keys=True, default=str),
                collected_at,
            )
            for row in frame.to_dict("records")
        ]
        with self._connect() as connection:
            connection.executemany(
                f"""
                INSERT OR IGNORE INTO {table}(raw_key,payload,collected_at)
                VALUES(?,?,?)
                """,
                records,
            )

    def upsert_metadata(self, frame: pd.DataFrame) -> None:
        with self._connect() as connection:
            connection.executemany(
                """
                INSERT INTO metadata(symbol,name,sector,industry) VALUES(?,?,?,?)
                ON CONFLICT(symbol) DO UPDATE SET
                    name=excluded.name, sector=excluded.sector, industry=excluded.industry
                """,
                [
                    (row["symbol"], row["name"], row["sector"], row["industry"])
                    for row in frame.to_dict("records")
                ],
            )

    def upsert_news(self, frame: pd.DataFrame) -> None:
        if frame.empty:
            return 0
        records = []
        for row in frame.to_dict("records"):
            row = dict(row)
            published = row.get("published_at")
            if hasattr(published, "isoformat"):
                published = published.isoformat()
            collected = row.get("collected_at")
            if hasattr(collected, "isoformat"):
                collected = collected.isoformat()
            records.append((
                row.get("fingerprint"),
                row.get("provider_id"),
                row.get("title"),
                row.get("description"),
                row.get("content"),
                row.get("url"),
                row.get("image_url"),
                row.get("source"),
                row.get("author"),
                published,
                row.get("query"),
                row.get("symbol"),
                row.get("sector"),
                row.get("industry"),
                row.get("market"),
                row.get("article_id"),
                collected,
                row.get("quality_status"),
                row.get("invalid_fields"),
            ))
        with self._connect() as connection:
            connection.executemany(
                """
                INSERT OR REPLACE INTO news(
                    fingerprint,provider_id,title,description,content,url,image_url,
                    source,author,published_at,query,symbol,sector,industry,
                    market,article_id,collected_at,quality_status,invalid_fields
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                records,
            )
        return len(records)

    def upsert_market(self, frame: pd.DataFrame) -> None:
        if frame.empty:
            return 0
        records = []
        for row in frame.to_dict("records"):
            date_value = row["date"]
            if hasattr(date_value, "isoformat"):
                date_value = date_value.isoformat()
            records.append((
                row["symbol"], date_value, row["interval"], row["open"], row["high"],
                row["low"], row["close"], row["adj_close"], row["volume"],
                row.get("source"),
                row["collected_at"].isoformat()
                if hasattr(row.get("collected_at"), "isoformat")
                else row.get("collected_at"),
                int(bool(row.get("price_adjusted"))),
                row.get("quality_status"),
                row.get("invalid_fields"),
            ))
        with self._connect() as connection:
            connection.executemany(
                """
                INSERT INTO market(
                    symbol,date,interval,open,high,low,close,adj_close,volume,
                    source,collected_at,price_adjusted,quality_status,invalid_fields
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(symbol,date,interval) DO UPDATE SET
                    open=excluded.open, high=excluded.high, low=excluded.low,
                    close=excluded.close, adj_close=excluded.adj_close,
                    volume=excluded.volume
                """,
                records,
            )
        return len(records)

    def upsert_execution(self, summary: dict[str, object]) -> None:
        universe = ",".join(str(symbol) for symbol in summary.get("universe", []))
        errors = summary.get("errors", [])
        error_text = "; ".join(errors) if isinstance(errors, list) else str(errors)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO executions(
                    executed_at,news_source,market_source,universe,
                    articles_retrieved,market_rows_retrieved,news_cleaned,
                    market_cleaned,duplicates,rejected,stored,errors
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    summary.get("executed_at"),
                    summary.get("news_source"),
                    summary.get("market_source"),
                    universe,
                    summary.get("articles_retrieved", 0),
                    summary.get("market_rows_retrieved", 0),
                    summary.get("news_cleaned", 0),
                    summary.get("market_cleaned", 0),
                    summary.get("duplicates", 0),
                    summary.get("rejected", 0),
                    summary.get("stored", 0),
                    error_text,
                ),
            )

    def read_news(self) -> pd.DataFrame:
        with self._connect() as connection:
            return pd.read_sql_query("SELECT * FROM news ORDER BY published_at DESC", connection)

    def read_market(self, symbol: str | None = None) -> pd.DataFrame:
        query = "SELECT * FROM market"
        parameters: tuple[object, ...] = ()
        if symbol:
            query += " WHERE symbol = ?"
            parameters = (symbol.upper(),)
        query += " ORDER BY date"
        with self._connect() as connection:
            return pd.read_sql_query(query, connection, params=parameters)

    def read_executions(self) -> pd.DataFrame:
        with self._connect() as connection:
            return pd.read_sql_query(
                "SELECT * FROM executions ORDER BY executed_at DESC",
                connection,
            )
