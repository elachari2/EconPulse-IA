from __future__ import annotations

from datetime import date
from typing import Iterable

import pandas as pd


def sentiment_score(label: object, confidence: object) -> float | None:
    normalized = str(label or "").strip().lower()
    if not normalized:
        return None
    try:
        confidence_value = max(0.0, min(1.0, float(confidence)))
    except (TypeError, ValueError):
        confidence_value = 0.0
    if normalized in {"positive", "pos"}:
        return confidence_value
    if normalized in {"negative", "neg"}:
        return -confidence_value
    if normalized in {"neutral", "neutre", "neutral"}:
        return 0.0
    return None


class CompanySectorIntelligenceService:
    def __init__(self, store):
        self.store = store

    @staticmethod
    def _clean_records(frame: pd.DataFrame) -> list[dict]:
        if frame.empty:
            return []
        return frame.where(pd.notna(frame), None).to_dict("records")

    def _news_for_symbols(self, symbols: Iterable[str], start_date: date | None = None, end_date: date | None = None) -> pd.DataFrame:
        news = self.store.read_news()
        if news.empty:
            return news
        symbol_set = {str(symbol).strip().upper() for symbol in symbols}
        def belongs(row) -> bool:
            values = {
                str(row.get("symbol") or "").strip().upper(),
                str(row.get("query") or "").strip().upper(),
            }
            split_values = set()
            for value in values:
                split_values.update(part.strip().upper() for part in value.split(",") if part.strip())
            return bool(symbol_set.intersection(split_values))
        news = news.loc[news.apply(belongs, axis=1)].copy()
        if start_date or end_date:
            dates = pd.to_datetime(news["published_at"], utc=True, errors="coerce")
            if start_date:
                news = news.loc[dates >= pd.Timestamp(start_date, tz="UTC")]
                dates = pd.to_datetime(news["published_at"], utc=True, errors="coerce")
            if end_date:
                news = news.loc[dates <= pd.Timestamp(end_date, tz="UTC")]
        return news

    def _sentiment_summary(self, news: pd.DataFrame) -> dict:
        if news.empty:
            return {
                "analyzed_news": 0,
                "positive": 0,
                "negative": 0,
                "neutral": 0,
                "average_score": None,
                "trend": [],
                "status": "no_data",
            }
        frame = news.copy()
        labels = frame.get("sentiment_label")
        confidence = frame.get("sentiment_confidence")
        if labels is None:
            labels = pd.Series([None] * len(frame))
        if confidence is None:
            confidence = pd.Series([None] * len(frame))
        label_values = labels.astype("string").fillna("").str.lower()
        analyzed = label_values.isin(["positive", "positive", "pos", "negative", "neg", "neutral", "neutre"])
        scores = [
            sentiment_score(label, confidence_value)
            for label, confidence_value in zip(label_values.tolist(), confidence.tolist())
        ]
        valid_scores = [score for score in scores if score is not None]
        counts = {
            "positive": int(label_values.isin(["positive", "pos"]).sum()),
            "negative": int(label_values.isin(["negative", "neg"]).sum()),
            "neutral": int(label_values.isin(["neutral", "neutre"]).sum()),
        }
        frame["sentiment_score"] = scores
        frame["date"] = pd.to_datetime(frame.get("published_at"), utc=True, errors="coerce").dt.strftime("%Y-%m-%d")
        trend_frame = frame.dropna(subset=["sentiment_score", "date"]).groupby("date", as_index=False)["sentiment_score"].mean()
        trend = [
            {"date": row["date"], "average_score": round(float(row["sentiment_score"]), 6)}
            for row in trend_frame.to_dict("records")
        ]
        return {
            "analyzed_news": int(analyzed.sum()),
            **counts,
            "average_score": (round(sum(valid_scores) / len(valid_scores), 6)) if valid_scores else None,
            "trend": trend,
            "status": "available" if valid_scores else "no_data",
        }

    def company_overview(self, symbol: str, start_date: date | None = None, end_date: date | None = None) -> dict:
        symbol = symbol.strip().upper()
        metadata = self.store.read_metadata()
        profile_rows = metadata.loc[metadata["symbol"].astype("string").str.upper() == symbol]
        profile = profile_rows.iloc[0].to_dict() if not profile_rows.empty else {"symbol": symbol}

        news = self._news_for_symbols([symbol], start_date, end_date)
        sentiment = self._sentiment_summary(news)
        events = self.store.read_financial_events(symbol=symbol, start_date=start_date.isoformat() if start_date else None, end_date=end_date.isoformat() if end_date else None)
        event_counts = events["event_type"].fillna("Other").value_counts().to_dict() if not events.empty else {}

        market = self.store.read_market(symbol)
        indicators = pd.DataFrame()
        if hasattr(self.store, "read_market_indicators"):
            indicators = self.store.read_market_indicators(
                symbol,
                start_date.isoformat() if start_date else None,
                end_date.isoformat() if end_date else None,
            )
        if indicators.empty and not market.empty:
            from .indicators import calculate_technical_indicators
            indicators = calculate_technical_indicators(market)

        latest = indicators.iloc[-1].to_dict() if not indicators.empty else {}
        event_summary = [
            {"event_type": event_type, "count": int(count)}
            for event_type, count in event_counts.items()
        ]
        return {
            "profile": profile,
            "news_count": len(news),
            "sentiment": sentiment,
            "events": event_summary,
            "technical": {
                "latest_close": latest.get("close"),
                "daily_return": latest.get("daily_return"),
                "sma_20": latest.get("sma_20"),
                "sma_50": latest.get("sma_50"),
                "ema_20": latest.get("ema_20"),
                "rsi_14": latest.get("rsi_14"),
                "macd": latest.get("macd"),
                "historical_volatility": latest.get("historical_volatility"),
            },
            "summary": self._company_summary(profile, sentiment, len(events), latest),
        }

    @staticmethod
    def _company_summary(profile: dict, sentiment: dict, event_count: int, latest: dict) -> str:
        name = profile.get("name") or profile.get("symbol") or "The company"
        sentiment_status = sentiment["status"]
        sentiment_text = (
            f"Average sentiment score is {sentiment['average_score']:.2f}."
            if sentiment["average_score"] is not None
            else "No sentiment annotation is available."
        )
        return f"{name} has {event_count} detected event(s). {sentiment_text}"

    def company_comparison(self, symbols: list[str], start_date: date | None = None, end_date: date | None = None) -> dict:
        items = [self.company_overview(symbol, start_date, end_date) for symbol in symbols]
        return {"total": len(items), "items": items}

    def sector_overview(self, sector: str, start_date: date | None = None, end_date: date | None = None) -> dict:
        metadata = self.store.read_metadata()
        sector_rows = metadata.loc[metadata["sector"].astype("string").str.lower() == sector.lower()]
        symbols = sector_rows["symbol"].dropna().astype("string").str.upper().tolist()
        news = self._news_for_symbols(symbols, start_date, end_date)
        sentiment = self._sentiment_summary(news)
        events = self.store.read_financial_events(sector=sector, start_date=start_date.isoformat() if start_date else None, end_date=end_date.isoformat() if end_date else None)
        event_counts = events["event_type"].fillna("Other").value_counts().to_dict() if not events.empty else {}
        companies = []
        for symbol in symbols:
            overview = self.company_overview(symbol, start_date, end_date)
            companies.append({
                "symbol": symbol,
                "name": overview["profile"].get("name"),
                "news_count": overview["news_count"],
                "average_sentiment": overview["sentiment"]["average_score"],
                "event_count": sum(item["count"] for item in overview["events"]),
                "rsi_14": overview["technical"]["rsi_14"],
                "latest_close": overview["technical"]["latest_close"],
            })
        companies.sort(
            key=lambda item: (
                item["average_sentiment"] is not None,
                item["average_sentiment"] or 0,
            ),
            reverse=True,
        )
        return {
            "sector": sector,
            "company_count": len(symbols),
            "news_count": len(news),
            "sentiment": sentiment,
            "events": [{"event_type": event_type, "count": int(count)} for event_type, count in event_counts.items()],
            "companies": companies,
            "summary": f"{sector} contains {len(symbols)} companies and {len(news)} related news articles.",
        }

    def sector_comparison(self, start_date: date | None = None, end_date: date | None = None) -> dict:
        metadata = self.store.read_metadata()
        sectors = sorted(metadata["sector"].dropna().astype("string").unique().tolist())
        items = [self.sector_overview(sector, start_date, end_date) for sector in sectors]
        return {"total": len(items), "items": items}
