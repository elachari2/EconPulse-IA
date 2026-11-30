from __future__ import annotations

import sqlite3
import json
import hashlib
import math
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


class SQLiteStore:
    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._active_connection: sqlite3.Connection | None = None
        self._create_schema()

    def _connect(self) -> sqlite3.Connection:
        if self._active_connection is not None:
            return self._active_connection
        return sqlite3.connect(self.database_path)

    def begin(self) -> None:
        if self._active_connection is not None:
            raise RuntimeError("A transaction is already active")
        self._active_connection = sqlite3.connect(self.database_path)
        self._active_connection.execute("BEGIN")

    def commit(self) -> None:
        if self._active_connection is None:
            return
        self._active_connection.commit()
        self._active_connection.close()
        self._active_connection = None

    def rollback(self) -> None:
        if self._active_connection is None:
            return
        self._active_connection.rollback()
        self._active_connection.close()
        self._active_connection = None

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
                CREATE TABLE IF NOT EXISTS quarantine (
                    quarantine_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    dataset_type TEXT,
                    source TEXT,
                    row_payload TEXT,
                    invalid_fields TEXT,
                    collected_at TEXT
                );
                CREATE TABLE IF NOT EXISTS market_indicators (
                    symbol TEXT NOT NULL,
                    date TEXT NOT NULL,
                    interval TEXT NOT NULL DEFAULT '1d',
                    close REAL,
                    daily_return REAL,
                    sma_20 REAL,
                    sma_50 REAL,
                    ema_20 REAL,
                    rsi_14 REAL,
                    macd REAL,
                    macd_signal REAL,
                    macd_histogram REAL,
                    historical_volatility REAL,
                    calculated_at TEXT NOT NULL,
                    model TEXT NOT NULL DEFAULT 'econpulse-indicators-v1',
                    PRIMARY KEY (symbol, date, interval)
                );
                CREATE TABLE IF NOT EXISTS financial_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    article_id TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    company TEXT,
                    symbol TEXT,
                    sector TEXT,
                    event_type TEXT NOT NULL,
                    event_description TEXT,
                    summary TEXT,
                    importance TEXT NOT NULL,
                    extracted_entities TEXT NOT NULL,
                    source TEXT,
                    event_date TEXT,
                    analysis_timestamp TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    confidence REAL,
                    status TEXT NOT NULL,
                    error_message TEXT,
                    reanalyzed_at TEXT,
                    UNIQUE(fingerprint, event_type)
                );
                CREATE TABLE IF NOT EXISTS financial_insights (
                    insight_id TEXT PRIMARY KEY,
                    scope_type TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    category TEXT NOT NULL,
                    importance TEXT NOT NULL,
                    title TEXT NOT NULL,
                    explanation TEXT,
                    period_start TEXT,
                    period_end TEXT,
                    evidence TEXT NOT NULL,
                    sources TEXT NOT NULL,
                    generated_at TEXT NOT NULL,
                    disclaimer TEXT
                );
                """
            )
            self._ensure_column(connection, "metadata", "exchange", "TEXT")
            self._ensure_column(connection, "metadata", "country", "TEXT")
            self._ensure_column(connection, "news", "sentiment_label", "TEXT")
            self._ensure_column(connection, "news", "sentiment_confidence", "REAL")
            self._ensure_column(connection, "news", "data_type", "TEXT")
            self._ensure_column(connection, "executions", "news_read", "INTEGER")
            self._ensure_column(connection, "executions", "market_read", "INTEGER")
            self._ensure_column(connection, "executions", "news_rejected", "INTEGER")
            self._ensure_column(connection, "executions", "market_rejected", "INTEGER")
            self._ensure_column(connection, "executions", "dataset_mode", "TEXT")
            self._ensure_column(connection, "executions", "quarantined", "INTEGER")
            self._ensure_column(connection, "executions", "news_inserted_or_updated", "INTEGER")
            self._ensure_column(connection, "executions", "market_inserted_or_updated", "INTEGER")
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
        connection = self._connect()
        connection.executemany(
                f"""
                INSERT OR IGNORE INTO {table}(raw_key,payload,collected_at)
                VALUES(?,?,?)
                """,
                records,
            )

    def upsert_metadata(self, frame: pd.DataFrame) -> None:
        connection = self._connect()
        connection.executemany(
                """
                INSERT INTO metadata(symbol,name,sector,industry,exchange,country)
                VALUES(?,?,?,?,?,?)
                ON CONFLICT(symbol) DO UPDATE SET
                    name=excluded.name, sector=excluded.sector, industry=excluded.industry,
                    exchange=excluded.exchange, country=excluded.country
                """,
                [
                    (
                        row["symbol"],
                        row["name"],
                        row["sector"],
                        row["industry"],
                        row.get("exchange"),
                        row.get("country"),
                    )
                    for row in frame.to_dict("records")
                ],
            )

    def upsert_quarantine(
        self,
        frame: pd.DataFrame,
        dataset_type: str,
        source: str,
    ) -> int:
        if frame.empty:
            return 0
        collected_at = datetime.now(timezone.utc).isoformat()
        connection = self._connect()
        records = 0
        for row in frame.to_dict("records"):
            connection.execute(
                """
                INSERT INTO quarantine(
                    dataset_type, source, row_payload, invalid_fields, collected_at
                ) VALUES(?, ?, ?, ?, ?)
                """,
                (
                    dataset_type,
                    source,
                    json.dumps(row, sort_keys=True, default=str),
                    row.get("invalid_fields"),
                    collected_at,
                ),
            )
            records += 1
        return records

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
                row.get("sentiment_label"),
                row.get("sentiment_confidence"),
                row.get("data_type"),
            ))
        connection = self._connect()
        connection.executemany(
                """
                INSERT OR REPLACE INTO news(
                    fingerprint,provider_id,title,description,content,url,image_url,
                    source,author,published_at,query,symbol,sector,industry,
                    market,article_id,collected_at,quality_status,invalid_fields,
                    sentiment_label,sentiment_confidence,data_type
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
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
        connection = self._connect()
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
        connection = self._connect()
        connection.execute(
                """
                INSERT INTO executions(
                    executed_at,news_source,market_source,universe,
                    articles_retrieved,market_rows_retrieved,news_cleaned,
                    market_cleaned,duplicates,rejected,stored,errors,
                    news_read,market_read,news_rejected,market_rejected,
                    dataset_mode,quarantined,
                    news_inserted_or_updated,market_inserted_or_updated
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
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
                    summary.get("news_read", 0),
                    summary.get("market_read", 0),
                    summary.get("news_rejected", 0),
                    summary.get("market_rejected", 0),
                    summary.get("dataset_mode"),
                    summary.get("quarantined", 0),
                    summary.get("news_inserted_or_updated", 0),
                    summary.get("market_inserted_or_updated", 0),
                ),
            )

    def read_news(self) -> pd.DataFrame:
        with self._connect() as connection:
            return pd.read_sql_query("SELECT * FROM news ORDER BY published_at DESC", connection)

    def read_metadata(self) -> pd.DataFrame:
        with self._connect() as connection:
            return pd.read_sql_query("SELECT * FROM metadata ORDER BY symbol", connection)

    def read_market(self, symbol: str | None = None) -> pd.DataFrame:
        query = "SELECT * FROM market"
        parameters: tuple[object, ...] = ()
        if symbol:
            query += " WHERE symbol = ?"
            parameters = (symbol.upper(),)
        query += " ORDER BY date"
        with self._connect() as connection:
            return pd.read_sql_query(query, connection, params=parameters)

    def upsert_market_indicators(self, frame: pd.DataFrame) -> int:
        if frame.empty:
            return 0
        calculated_at = datetime.now(timezone.utc).isoformat()
        records = []
        for row in frame.to_dict("records"):
            def nullable(key):
                value = row.get(key)
                if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
                    return None
                return None if pd.isna(value) else value
            records.append((
                row["symbol"],
                str(row["date"]),
                row.get("interval", "1d"),
                nullable("close"),
                nullable("daily_return"),
                nullable("sma_20"),
                nullable("sma_50"),
                nullable("ema_20"),
                nullable("rsi_14"),
                nullable("macd"),
                nullable("macd_signal"),
                nullable("macd_histogram"),
                nullable("historical_volatility"),
                calculated_at,
                "econpulse-indicators-v1",
            ))
        connection = self._connect()
        connection.executemany(
            """
            INSERT INTO market_indicators(
                symbol,date,interval,close,daily_return,sma_20,sma_50,ema_20,
                rsi_14,macd,macd_signal,macd_histogram,historical_volatility,
                calculated_at,model
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(symbol,date,interval) DO UPDATE SET
                close=excluded.close,
                daily_return=excluded.daily_return,
                sma_20=excluded.sma_20,
                sma_50=excluded.sma_50,
                ema_20=excluded.ema_20,
                rsi_14=excluded.rsi_14,
                macd=excluded.macd,
                macd_signal=excluded.macd_signal,
                macd_histogram=excluded.macd_histogram,
                historical_volatility=excluded.historical_volatility,
                calculated_at=excluded.calculated_at,
                model=excluded.model
            """,
            records,
        )
        if self._active_connection is None:
            connection.commit()
            connection.close()
        return len(records)

    def read_market_indicators(
        self,
        symbol: str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> pd.DataFrame:
        query = "SELECT * FROM market_indicators WHERE symbol = ?"
        parameters: list[object] = [symbol.upper()]
        if start_date:
            query += " AND date >= ?"
            parameters.append(start_date)
        if end_date:
            query += " AND date <= ?"
            parameters.append(end_date)
        query += " ORDER BY date"
        with self._connect() as connection:
            return pd.read_sql_query(query, connection, params=parameters)

    def read_executions(self) -> pd.DataFrame:
        with self._connect() as connection:
            return pd.read_sql_query(
                "SELECT * FROM executions ORDER BY executed_at DESC",
                connection,
            )

    def upsert_financial_events(self, events) -> int:
        records = [event if isinstance(event, dict) else event.__dict__ for event in events]
        if not records:
            return 0
        connection = self._connect()
        for event in records:
            row = dict(event)
            row["extracted_entities"] = json.dumps(row.get("extracted_entities") or {})
            row["reanalyzed_at"] = datetime.now(timezone.utc).isoformat()
            connection.execute(
                """
                INSERT INTO financial_events(
                    article_id,fingerprint,company,symbol,sector,event_type,
                    event_description,summary,importance,extracted_entities,
                    source,event_date,analysis_timestamp,provider,model,
                    confidence,status,error_message,reanalyzed_at
                ) VALUES(
                    :article_id,:fingerprint,:company,:symbol,:sector,:event_type,
                    :event_description,:summary,:importance,:extracted_entities,
                    :source,:event_date,:analysis_timestamp,:provider,:model,
                    :confidence,:status,:error_message,:reanalyzed_at
                )
                ON CONFLICT(fingerprint, event_type) DO UPDATE SET
                    company=excluded.company,
                    symbol=excluded.symbol,
                    sector=excluded.sector,
                    event_description=excluded.event_description,
                    summary=excluded.summary,
                    importance=excluded.importance,
                    extracted_entities=excluded.extracted_entities,
                    source=excluded.source,
                    event_date=excluded.event_date,
                    analysis_timestamp=excluded.analysis_timestamp,
                    provider=excluded.provider,
                    model=excluded.model,
                    confidence=excluded.confidence,
                    status=excluded.status,
                    error_message=excluded.error_message,
                    reanalyzed_at=excluded.reanalyzed_at
                """,
                row,
            )
        if self._active_connection is None:
            connection.commit()
            connection.close()
        return len(records)

    def delete_financial_events(self, article_id: str) -> int:
        connection = self._connect()
        cursor = connection.execute(
            "DELETE FROM financial_events WHERE article_id = ?",
            (article_id,),
        )
        if self._active_connection is None:
            connection.commit()
            connection.close()
        return cursor.rowcount

    def read_financial_events(
        self,
        category: str | None = None,
        symbol: str | None = None,
        sector: str | None = None,
        importance: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        search: str | None = None,
    ) -> pd.DataFrame:
        query = "SELECT * FROM financial_events WHERE 1=1"
        params: list[object] = []
        if category:
            query += " AND event_type = ?"
            params.append(category)
        if symbol:
            query += " AND symbol = ?"
            params.append(symbol.upper())
        if sector:
            query += " AND sector = ?"
            params.append(sector)
        if importance:
            query += " AND importance = ?"
            params.append(importance)
        if start_date:
            query += " AND event_date >= ?"
            params.append(start_date)
        if end_date:
            query += " AND event_date <= ?"
            params.append(end_date)
        if search:
            query += " AND (LOWER(COALESCE(company,'')) LIKE ? OR LOWER(COALESCE(summary,'')) LIKE ?)"
            params.extend([f"%{search.lower()}%", f"%{search.lower()}%"])
        query += " ORDER BY analysis_timestamp DESC, event_id DESC"
        connection = self._connect()
        return pd.read_sql_query(query, connection, params=params)

    def read_financial_event_article(self, article_id: str) -> dict | None:
        connection = self._connect()
        row = connection.execute(
            "SELECT * FROM news WHERE fingerprint = ?",
            (article_id,),
        ).fetchone()
        if row is None:
            return None
        columns = [item[1] for item in connection.execute("PRAGMA table_info(news)").fetchall()]
        return dict(zip(columns, row))

    def upsert_financial_insights(self, insights) -> int:
        records = [insight if isinstance(insight, dict) else insight.__dict__ for insight in insights]
        if not records:
            return 0
        connection = self._connect()
        for insight in records:
            row = dict(insight)
            row["evidence"] = json.dumps(row.get("metrics") or {})
            row["sources"] = json.dumps(row.get("sources") or [])
            row.setdefault("disclaimer", "Observation derived from available data; it is not investment advice.")
            connection.execute(
                """
                INSERT INTO financial_insights(
                    insight_id,scope_type,scope,category,importance,title,
                    explanation,period_start,period_end,evidence,sources,
                    generated_at,disclaimer
                ) VALUES(
                    :insight_id,:scope_type,:scope,:category,:importance,:title,
                    :explanation,:period_start,:period_end,:evidence,:sources,
                    :generated_at,:disclaimer
                )
                ON CONFLICT(insight_id) DO UPDATE SET
                    category=excluded.category,
                    importance=excluded.importance,
                    title=excluded.title,
                    explanation=excluded.explanation,
                    period_start=excluded.period_start,
                    period_end=excluded.period_end,
                    evidence=excluded.evidence,
                    sources=excluded.sources,
                    generated_at=excluded.generated_at,
                    disclaimer=excluded.disclaimer
                """,
                row,
            )
        if self._active_connection is None:
            connection.commit()
            connection.close()
        return len(records)

    def read_financial_insights(
        self,
        category: str | None = None,
        importance: str | None = None,
        scope_type: str | None = None,
        scope: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> pd.DataFrame:
        query = "SELECT * FROM financial_insights WHERE 1=1"
        params: list[object] = []
        if category:
            query += " AND category = ?"
            params.append(category)
        if importance:
            query += " AND importance = ?"
            params.append(importance)
        if scope_type:
            query += " AND scope_type = ?"
            params.append(scope_type)
        if scope:
            query += " AND scope = ?"
            params.append(scope)
        if start_date:
            query += " AND COALESCE(period_end, period_start, '') >= ?"
            params.append(start_date)
        if end_date:
            query += " AND COALESCE(period_start, period_end, '') <= ?"
            params.append(end_date)
        query += " ORDER BY generated_at DESC"
        connection = self._connect()
        return pd.read_sql_query(query, connection, params=params)
