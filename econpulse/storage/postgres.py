from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone

import pandas as pd
import psycopg


class PostgresStore:
    def __init__(self, database_url: str):
        self.database_url = database_url.replace(
            "postgresql+psycopg://",
            "postgresql://",
        )
        self._active_connection = None
        with psycopg.connect(database_url) as connection:
            connection.execute("SELECT 1")
        self._create_schema()

    def _connect(self):
        if self._active_connection is not None:
            return self._active_connection
        return psycopg.connect(self.database_url)

    def begin(self) -> None:
        if self._active_connection is not None:
            raise RuntimeError("A transaction is already active")
        self._active_connection = psycopg.connect(self.database_url)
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
        statements = [
            """CREATE TABLE IF NOT EXISTS executions (
                execution_id BIGSERIAL PRIMARY KEY, executed_at TEXT,
                news_source TEXT, market_source TEXT, universe TEXT,
                articles_retrieved INTEGER, market_rows_retrieved INTEGER,
                news_cleaned INTEGER, market_cleaned INTEGER, duplicates INTEGER,
                rejected INTEGER, stored INTEGER, errors TEXT,
                news_read INTEGER, market_read INTEGER,
                news_rejected INTEGER, market_rejected INTEGER,
                dataset_mode TEXT, quarantined INTEGER
                , news_inserted_or_updated INTEGER
                , market_inserted_or_updated INTEGER
            )""",
            """CREATE TABLE IF NOT EXISTS raw_news (
                raw_key TEXT PRIMARY KEY, payload JSONB NOT NULL, collected_at TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS raw_market (
                raw_key TEXT PRIMARY KEY, payload JSONB NOT NULL, collected_at TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS metadata (
                symbol TEXT PRIMARY KEY, name TEXT, sector TEXT, industry TEXT,
                exchange TEXT, country TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS news (
                fingerprint TEXT PRIMARY KEY, provider_id TEXT, title TEXT,
                description TEXT, content TEXT, url TEXT, image_url TEXT,
                source TEXT, author TEXT, published_at TEXT, query TEXT,
                symbol TEXT, sector TEXT, industry TEXT, market TEXT,
                article_id TEXT, collected_at TEXT, quality_status TEXT,
                invalid_fields TEXT, sentiment_label TEXT,
                sentiment_confidence DOUBLE PRECISION, data_type TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS market (
                symbol TEXT, date TEXT, interval TEXT,
                open DOUBLE PRECISION, high DOUBLE PRECISION,
                low DOUBLE PRECISION, close DOUBLE PRECISION,
                adj_close DOUBLE PRECISION, volume DOUBLE PRECISION,
                source TEXT, collected_at TEXT, price_adjusted INTEGER,
                quality_status TEXT, invalid_fields TEXT,
                PRIMARY KEY (symbol, date, interval)
            )""",
            """CREATE TABLE IF NOT EXISTS quarantine (
                quarantine_id BIGSERIAL PRIMARY KEY, dataset_type TEXT,
                source TEXT, row_payload JSONB NOT NULL, invalid_fields TEXT,
                collected_at TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS market_indicators (
                symbol TEXT NOT NULL,
                date TEXT NOT NULL,
                interval TEXT NOT NULL DEFAULT '1d',
                close DOUBLE PRECISION,
                daily_return DOUBLE PRECISION,
                sma_20 DOUBLE PRECISION,
                sma_50 DOUBLE PRECISION,
                ema_20 DOUBLE PRECISION,
                rsi_14 DOUBLE PRECISION,
                macd DOUBLE PRECISION,
                macd_signal DOUBLE PRECISION,
                macd_histogram DOUBLE PRECISION,
                historical_volatility DOUBLE PRECISION,
                calculated_at TEXT NOT NULL,
                model TEXT NOT NULL DEFAULT 'econpulse-indicators-v1',
                PRIMARY KEY (symbol, date, interval)
            )""",
            """CREATE TABLE IF NOT EXISTS financial_events (
                event_id BIGSERIAL PRIMARY KEY,
                article_id TEXT NOT NULL,
                fingerprint TEXT NOT NULL,
                company TEXT,
                symbol TEXT,
                sector TEXT,
                event_type TEXT NOT NULL,
                event_description TEXT,
                summary TEXT,
                importance TEXT NOT NULL,
                extracted_entities JSONB NOT NULL DEFAULT '{}'::JSONB,
                source TEXT,
                event_date TEXT,
                analysis_timestamp TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                confidence DOUBLE PRECISION,
                status TEXT NOT NULL,
                error_message TEXT,
                UNIQUE(fingerprint, event_type)
            )""",
                        """CREATE TABLE IF NOT EXISTS financial_insights (
                insight_id TEXT PRIMARY KEY,
                scope_type TEXT NOT NULL,
                scope TEXT NOT NULL,
                category TEXT NOT NULL,
                importance TEXT NOT NULL,
                title TEXT NOT NULL,
                explanation TEXT,
                period_start TEXT,
                period_end TEXT,
                evidence JSONB NOT NULL DEFAULT '{}'::JSONB,
                sources JSONB NOT NULL DEFAULT '[]'::JSONB,
                confidence FLOAT,
                limitations JSONB NOT NULL DEFAULT '[]'::JSONB,
                generated_at TEXT NOT NULL,
                disclaimer TEXT
            )""",
,
        ]
        with self._connect() as connection:
            for statement in statements:
                connection.execute(statement)
            self._migrate_columns(connection)
            self._migrate_foreign_keys(connection)

    def _migrate_columns(self, connection) -> None:
        connection.execute(
            "ALTER TABLE financial_events ADD COLUMN IF NOT EXISTS reanalyzed_at TEXT"
        )
        connection.execute(
            "ALTER TABLE executions ADD COLUMN IF NOT EXISTS news_inserted_or_updated INTEGER"
        )
        connection.execute(
            "ALTER TABLE executions ADD COLUMN IF NOT EXISTS market_inserted_or_updated INTEGER"
        )
        connection.execute(
            "ALTER TABLE metadata ADD COLUMN IF NOT EXISTS exchange TEXT"
        )
        connection.execute(
            "ALTER TABLE metadata ADD COLUMN IF NOT EXISTS country TEXT"
        )
        connection.execute(
            "ALTER TABLE news ADD COLUMN IF NOT EXISTS sentiment_label TEXT"
        )
        connection.execute(
            "ALTER TABLE news ADD COLUMN IF NOT EXISTS sentiment_confidence DOUBLE PRECISION"
        )
        connection.execute(
            "ALTER TABLE news ADD COLUMN IF NOT EXISTS data_type TEXT"
        )
        connection.execute(
            "ALTER TABLE executions ADD COLUMN IF NOT EXISTS news_read INTEGER"
        )
        connection.execute(
            "ALTER TABLE executions ADD COLUMN IF NOT EXISTS market_read INTEGER"
        )
        connection.execute(
            "ALTER TABLE executions ADD COLUMN IF NOT EXISTS news_rejected INTEGER"
        )
        connection.execute(
            "ALTER TABLE executions ADD COLUMN IF NOT EXISTS market_rejected INTEGER"
        )
        connection.execute(
            "ALTER TABLE executions ADD COLUMN IF NOT EXISTS dataset_mode TEXT"
        )
        connection.execute(
            "ALTER TABLE executions ADD COLUMN IF NOT EXISTS quarantined INTEGER"
        )

    def _migrate_foreign_keys(self, connection) -> None:
        orphan_news = connection.execute(
            """
            SELECT COUNT(*) FROM news n
            LEFT JOIN metadata m ON m.symbol = n.symbol
            WHERE n.symbol IS NOT NULL AND m.symbol IS NULL
            """
        ).fetchone()[0]
        orphan_market = connection.execute(
            """
            SELECT COUNT(*) FROM market mkt
            LEFT JOIN metadata m ON m.symbol = mkt.symbol
            WHERE mkt.symbol IS NOT NULL AND m.symbol IS NULL
            """
        ).fetchone()[0]
        if orphan_news or orphan_market:
            return
        connection.execute(
            """
            DO $$
            BEGIN
              IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'fk_news_symbol'
              ) THEN
                ALTER TABLE news ADD CONSTRAINT fk_news_symbol
                FOREIGN KEY (symbol) REFERENCES metadata(symbol);
              END IF;
              IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'fk_market_symbol'
              ) THEN
                ALTER TABLE market ADD CONSTRAINT fk_market_symbol
                FOREIGN KEY (symbol) REFERENCES metadata(symbol);
              END IF;
            END $$;
            """
        )

    def upsert_raw_news(self, frame: pd.DataFrame) -> None:
        self._upsert_raw("raw_news", frame)

    def upsert_raw_market(self, frame: pd.DataFrame) -> None:
        self._upsert_raw("raw_market", frame)

    def upsert_quarantine(
        self,
        frame: pd.DataFrame,
        dataset_type: str,
        source: str,
    ) -> int:
        if frame.empty:
            return 0
        collected_at = datetime.now(timezone.utc).isoformat()
        records = 0
        connection = self._connect()
        for row in frame.to_dict("records"):
            payload = json.dumps(row, sort_keys=True, default=str)
            connection.execute(
                    """
                    INSERT INTO quarantine(
                        dataset_type, source, row_payload, invalid_fields, collected_at
                    ) VALUES(%s, %s, %s::JSONB, %s, %s)
                    """,
                    (
                        dataset_type,
                        source,
                        payload,
                        row.get("invalid_fields"),
                        collected_at,
                    ),
                )
            records += 1
        return records

    def _upsert_raw(self, table: str, frame: pd.DataFrame) -> None:
        if frame.empty:
            return
        collected_at = datetime.now(timezone.utc).isoformat()
        connection = self._connect()
        for row in frame.to_dict("records"):
            payload = json.dumps(row, sort_keys=True, default=str)
            raw_key = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            connection.execute(
                    f"""
                    INSERT INTO {table}(raw_key, payload, collected_at)
                    VALUES(%s, %s::JSONB, %s)
                    ON CONFLICT(raw_key) DO NOTHING
                    """,
                    (raw_key, payload, collected_at),
                )

    def upsert_metadata(self, frame: pd.DataFrame) -> None:
        connection = self._connect()
        for row in frame.to_dict("records"):
            row = dict(row)
            row.setdefault("exchange", None)
            row.setdefault("country", None)
            connection.execute(
                    """
                    INSERT INTO metadata(symbol, name, sector, industry, exchange, country)
                    VALUES(
                        %(symbol)s, %(name)s, %(sector)s, %(industry)s,
                        %(exchange)s, %(country)s
                    )
                    ON CONFLICT(symbol) DO UPDATE SET
                        name = EXCLUDED.name, sector = EXCLUDED.sector,
                        industry = EXCLUDED.industry,
                        exchange = EXCLUDED.exchange,
                        country = EXCLUDED.country
                    """,
                    row,
                )

    def upsert_news(self, frame: pd.DataFrame) -> int:
        if frame.empty:
            return 0
        records = []
        for row in frame.to_dict("records"):
            row = dict(row)
            for column in ("published_at", "collected_at"):
                value = row.get(column)
                if hasattr(value, "isoformat"):
                    row[column] = value.isoformat()
            row.setdefault("sentiment_label", None)
            row.setdefault("sentiment_confidence", None)
            row.setdefault("data_type", None)
            records.append(row)
        connection = self._connect()
        for row in records:
            connection.execute(
                """
                    INSERT INTO news(
                        fingerprint,provider_id,title,description,content,url,
                        image_url,source,author,published_at,query,symbol,
                        sector,industry,market,article_id,collected_at,
                        quality_status,invalid_fields,sentiment_label,
                        sentiment_confidence,data_type
                    ) VALUES(
                        %(fingerprint)s,%(provider_id)s,%(title)s,%(description)s,
                        %(content)s,%(url)s,%(image_url)s,%(source)s,%(author)s,
                        %(published_at)s,%(query)s,%(symbol)s,%(sector)s,%(industry)s,
                        %(market)s,%(article_id)s,%(collected_at)s,
                        %(quality_status)s,%(invalid_fields)s,%(sentiment_label)s,
                        %(sentiment_confidence)s,%(data_type)s
                    )
                    ON CONFLICT(fingerprint) DO UPDATE SET
                        title=EXCLUDED.title, description=EXCLUDED.description,
                        content=EXCLUDED.content,
                        quality_status=EXCLUDED.quality_status,
                        invalid_fields=EXCLUDED.invalid_fields,
                        sentiment_label=EXCLUDED.sentiment_label,
                        sentiment_confidence=EXCLUDED.sentiment_confidence,
                        data_type=EXCLUDED.data_type
                    """,
                row,
            )
        return len(records)

    def upsert_market(self, frame: pd.DataFrame) -> int:
        if frame.empty:
            return 0
        records = []
        for row in frame.to_dict("records"):
            row = dict(row)
            date_value = row["date"]
            collected = row.get("collected_at")
            row["date"] = date_value.isoformat() if hasattr(date_value, "isoformat") else date_value
            row["collected_at"] = collected.isoformat() if hasattr(collected, "isoformat") else collected
            row["price_adjusted"] = int(bool(row.get("price_adjusted")))
            records.append(row)
        connection = self._connect()
        for row in records:
            connection.execute(
                    """
                    INSERT INTO market(
                        symbol,date,interval,open,high,low,close,adj_close,
                        volume,source,collected_at,price_adjusted,
                        quality_status,invalid_fields
                    ) VALUES(
                        %(symbol)s,%(date)s,%(interval)s,%(open)s,%(high)s,%(low)s,
                        %(close)s,%(adj_close)s,%(volume)s,%(source)s,%(collected_at)s,
                        %(price_adjusted)s,%(quality_status)s,%(invalid_fields)s
                    )
                    ON CONFLICT(symbol,date,interval) DO UPDATE SET
                        open=EXCLUDED.open, high=EXCLUDED.high, low=EXCLUDED.low,
                        close=EXCLUDED.close, adj_close=EXCLUDED.adj_close,
                        volume=EXCLUDED.volume, source=EXCLUDED.source,
                        collected_at=EXCLUDED.collected_at,
                        price_adjusted=EXCLUDED.price_adjusted,
                        quality_status=EXCLUDED.quality_status,
                        invalid_fields=EXCLUDED.invalid_fields
                    """,
                row,
            )
        return len(records)

    def upsert_execution(self, summary: dict[str, object]) -> None:
        universe = ",".join(str(symbol) for symbol in summary.get("universe", []))
        errors = summary.get("errors", [])
        error_text = "; ".join(errors) if isinstance(errors, list) else str(errors)
        record = {
            "executed_at": summary.get("executed_at"),
            "news_source": summary.get("news_source"),
            "market_source": summary.get("market_source"),
            "universe": universe,
            "articles_retrieved": summary.get("articles_retrieved", 0),
            "market_rows_retrieved": summary.get("market_rows_retrieved", 0),
            "news_cleaned": summary.get("news_cleaned", 0),
            "market_cleaned": summary.get("market_cleaned", 0),
            "duplicates": summary.get("duplicates", 0),
            "rejected": summary.get("rejected", 0),
            "stored": summary.get("stored", 0),
            "errors": error_text,
            "news_read": summary.get("news_read", 0),
            "market_read": summary.get("market_read", 0),
            "news_rejected": summary.get("news_rejected", 0),
            "market_rejected": summary.get("market_rejected", 0),
            "dataset_mode": summary.get("dataset_mode"),
            "quarantined": summary.get("quarantined", 0),
            "news_inserted_or_updated": summary.get("news_inserted_or_updated", 0),
            "market_inserted_or_updated": summary.get("market_inserted_or_updated", 0),
        }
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
                ) VALUES(
                    %(executed_at)s,%(news_source)s,%(market_source)s,%(universe)s,
                    %(articles_retrieved)s,%(market_rows_retrieved)s,%(news_cleaned)s,
                    %(market_cleaned)s,%(duplicates)s,%(rejected)s,%(stored)s,%(errors)s,
                    %(news_read)s,%(market_read)s,%(news_rejected)s,%(market_rejected)s,
                    %(dataset_mode)s,%(quarantined)s,
                    %(news_inserted_or_updated)s,%(market_inserted_or_updated)s
                )
                """,
                record,
            )

    def read_news(self) -> pd.DataFrame:
        connection = self._connect()
        return pd.read_sql("SELECT * FROM news ORDER BY published_at DESC", connection)

    def read_metadata(self) -> pd.DataFrame:
        connection = self._connect()
        return pd.read_sql("SELECT * FROM metadata ORDER BY symbol", connection)

    def read_market(self, symbol: str | None = None) -> pd.DataFrame:
        connection = self._connect()
        if symbol:
            return pd.read_sql(
                "SELECT * FROM market WHERE symbol = %s ORDER BY date",
                connection,
                params=(symbol.upper(),),
            )
        return pd.read_sql("SELECT * FROM market ORDER BY date", connection)

    def upsert_market_indicators(self, frame: pd.DataFrame) -> int:
        if frame.empty:
            return 0
        calculated_at = datetime.now(timezone.utc).isoformat()
        records = []
        for row in frame.to_dict("records"):
            record = dict(row)
            for key, value in list(record.items()):
                if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
                    record[key] = None
                elif pd.isna(value):
                    record[key] = None
            record["interval"] = record.get("interval", "1d")
            record["calculated_at"] = calculated_at
            record["model"] = "econpulse-indicators-v1"
            record.setdefault("daily_return", None)
            record.setdefault("sma_20", None)
            record.setdefault("sma_50", None)
            record.setdefault("ema_20", None)
            record.setdefault("rsi_14", None)
            record.setdefault("macd", None)
            record.setdefault("macd_signal", None)
            record.setdefault("macd_histogram", None)
            record.setdefault("historical_volatility", None)
            records.append(record)
        connection = self._connect()
        for record in records:
            connection.execute(
                """
                INSERT INTO market_indicators(
                    symbol,date,interval,close,daily_return,sma_20,sma_50,ema_20,
                    rsi_14,macd,macd_signal,macd_histogram,historical_volatility,
                    calculated_at,model
                ) VALUES(
                    %(symbol)s,%(date)s,%(interval)s,%(close)s,%(daily_return)s,
                    %(sma_20)s,%(sma_50)s,%(ema_20)s,%(rsi_14)s,%(macd)s,
                    %(macd_signal)s,%(macd_histogram)s,%(historical_volatility)s,
                    %(calculated_at)s,%(model)s
                )
                ON CONFLICT(symbol,date,interval) DO UPDATE SET
                    close=EXCLUDED.close,
                    daily_return=EXCLUDED.daily_return,
                    sma_20=EXCLUDED.sma_20,
                    sma_50=EXCLUDED.sma_50,
                    ema_20=EXCLUDED.ema_20,
                    rsi_14=EXCLUDED.rsi_14,
                    macd=EXCLUDED.macd,
                    macd_signal=EXCLUDED.macd_signal,
                    macd_histogram=EXCLUDED.macd_histogram,
                    historical_volatility=EXCLUDED.historical_volatility,
                    calculated_at=EXCLUDED.calculated_at,
                    model=EXCLUDED.model
                """,
                record,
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
        query = "SELECT * FROM market_indicators WHERE symbol = %s"
        params: list[object] = [symbol.upper()]
        if start_date:
            query += " AND date >= %s"
            params.append(start_date)
        if end_date:
            query += " AND date <= %s"
            params.append(end_date)
        query += " ORDER BY date"
        connection = self._connect()
        return pd.read_sql(query, connection, params=params)

    def read_executions(self) -> pd.DataFrame:
        connection = self._connect()
        return pd.read_sql(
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
            row.setdefault("reanalyzed_at", datetime.now(timezone.utc).isoformat())
            connection.execute(
                """
                INSERT INTO financial_events(
                    article_id,fingerprint,company,symbol,sector,event_type,
                    event_description,summary,importance,extracted_entities,
                    source,event_date,analysis_timestamp,provider,model,
                    confidence,status,error_message,reanalyzed_at
                ) VALUES(
                    %(article_id)s,%(fingerprint)s,%(company)s,%(symbol)s,%(sector)s,%(event_type)s,
                    %(event_description)s,%(summary)s,%(importance)s,%(extracted_entities)s::JSONB,
                    %(source)s,%(event_date)s,%(analysis_timestamp)s,%(provider)s,%(model)s,
                    %(confidence)s,%(status)s,%(error_message)s,%(reanalyzed_at)s
                )
                ON CONFLICT(fingerprint, event_type) DO UPDATE SET
                    company=EXCLUDED.company,
                    symbol=EXCLUDED.symbol,
                    sector=EXCLUDED.sector,
                    event_description=EXCLUDED.event_description,
                    summary=EXCLUDED.summary,
                    importance=EXCLUDED.importance,
                    extracted_entities=EXCLUDED.extracted_entities,
                    source=EXCLUDED.source,
                    event_date=EXCLUDED.event_date,
                    analysis_timestamp=EXCLUDED.analysis_timestamp,
                    provider=EXCLUDED.provider,
                    model=EXCLUDED.model,
                    confidence=EXCLUDED.confidence,
                    status=EXCLUDED.status,
                    error_message=EXCLUDED.error_message,
                    reanalyzed_at=EXCLUDED.reanalyzed_at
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
            "DELETE FROM financial_events WHERE article_id = %s",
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
        params: dict[str, object] = {}
        if category:
            query += " AND event_type = %(category)s"
            params["category"] = category
        if symbol:
            query += " AND symbol = %(symbol)s"
            params["symbol"] = symbol.upper()
        if sector:
            query += " AND sector = %(sector)s"
            params["sector"] = sector
        if importance:
            query += " AND importance = %(importance)s"
            params["importance"] = importance
        if start_date:
            query += " AND event_date >= %(start_date)s"
            params["start_date"] = start_date
        if end_date:
            query += " AND event_date <= %(end_date)s"
            params["end_date"] = end_date
        if search:
            query += " AND (LOWER(COALESCE(company,'')) LIKE %(search)s OR LOWER(COALESCE(summary,'')) LIKE %(search)s)"
            params["search"] = f"%{search.lower()}%"
        query += " ORDER BY analysis_timestamp DESC, event_id DESC"
        connection = self._connect()
        return pd.read_sql(query, connection, params=params)

    def read_financial_event_article(self, article_id: str) -> dict | None:
        connection = self._connect()
        row = connection.execute(
            "SELECT * FROM news WHERE fingerprint = %s",
            (article_id,),
        ).fetchone()
        if row is None:
            return None
        columns = [description.name for description in connection.execute(
            "SELECT * FROM news WHERE FALSE"
        ).description]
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
                    %(insight_id)s,%(scope_type)s,%(scope)s,%(category)s,%(importance)s,%(title)s,
                    %(explanation)s,%(period_start)s,%(period_end)s,%(evidence)s::JSONB,%(sources)s::JSONB,
                    %(generated_at)s,%(disclaimer)s
                )
                ON CONFLICT(insight_id) DO UPDATE SET
                    category=EXCLUDED.category,
                    importance=EXCLUDED.importance,
                    title=EXCLUDED.title,
                    explanation=EXCLUDED.explanation,
                    period_start=EXCLUDED.period_start,
                    period_end=EXCLUDED.period_end,
                    evidence=EXCLUDED.evidence,
                    sources=EXCLUDED.sources,
                    generated_at=EXCLUDED.generated_at,
                    disclaimer=EXCLUDED.disclaimer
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
        params: dict[str, object] = {}
        if category:
            query += " AND category = %(category)s"
            params["category"] = category
        if importance:
            query += " AND importance = %(importance)s"
            params["importance"] = importance
        if scope_type:
            query += " AND scope_type = %(scope_type)s"
            params["scope_type"] = scope_type
        if scope:
            query += " AND scope = %(scope)s"
            params["scope"] = scope
        if start_date:
            query += " AND COALESCE(period_end, period_start, '') >= %(start_date)s"
            params["start_date"] = start_date
        if end_date:
            query += " AND COALESCE(period_start, period_end, '') <= %(end_date)s"
            params["end_date"] = end_date
        query += " ORDER BY generated_at DESC"
        connection = self._connect()
        return pd.read_sql(query, connection, params=params)
