from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone
from typing import Iterable

import pandas as pd

from .intelligence import CompanySectorIntelligenceService


class FinancialIntelligenceAggregator:
    def __init__(self, store):
        self.store = store
        self.company_sector = CompanySectorIntelligenceService(store)

    @staticmethod
    def _date_bounds(frame: pd.DataFrame, start_date: date | None, end_date: date | None) -> tuple[str | None, str | None]:
        if start_date:
            start = start_date.isoformat()
        elif not frame.empty and "published_at" in frame:
            parsed = pd.to_datetime(frame["published_at"], utc=True, errors="coerce").dropna()
            start = parsed.min().strftime("%Y-%m-%d") if not parsed.empty else None
        else:
            start = None
        if end_date:
            end = end_date.isoformat()
        elif not frame.empty and "published_at" in frame:
            parsed = pd.to_datetime(frame["published_at"], utc=True, errors="coerce").dropna()
            end = parsed.max().strftime("%Y-%m-%d") if not parsed.empty else None
        else:
            end = None
        return start, end

    @staticmethod
    def _safe_float(value: object) -> float | None:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if pd.notna(number) else None

    def _insight(
        self,
        *,
        scope_type: str,
        scope: str,
        category: str,
        title: str,
        explanation: str,
        period_start: str | None,
        period_end: str | None,
        importance: str,
        metrics: dict,
        sources: list[dict],
    ) -> dict:
        """Create an insight dict enriched with LLM explanation, confidence and limitations.

        * ``explanation`` is a brief placeholder – we replace it with the LLM output.
        * ``confidence`` is derived from available numeric signals (sentiment, technical, events).
        * ``limitations`` lists missing data sources.
        """
        # Build a minimal context for the LLM – include title, metrics and sources.
        from ..providers.llm import generate_explanation  # relative import within package

        llm_context = {
            "title": title,
            "category": category,
            "scope_type": scope_type,
            "scope": scope,
            "period_start": period_start,
            "period_end": period_end,
            "importance": importance,
            "metrics": metrics,
            "sources": sources,
        }
        # Attempt to generate a richer explanation via LLM (fallback inside wrapper).
        generated_explanation = generate_explanation(llm_context) or explanation

        # Compute a simple confidence score (0‑1). We weight sentiment, technical and events.
        confidence_parts = []
        # sentiment confidence if present in metrics
        sentiment_conf = metrics.get("average_sentiment")
        if isinstance(sentiment_conf, (int, float)):
            confidence_parts.append(abs(float(sentiment_conf)))
        # technical confidence – for example SMA/RSI proximity
        if "distance" in metrics:
            confidence_parts.append(1 - abs(float(metrics["distance"])) )  # nearer to SMA -> higher confidence
        # event importance – map High/Medium/Low to numeric
        if "high_events" in metrics:
            confidence_parts.append(min(1.0, float(metrics["high_events"]) / 10))
        confidence = round(sum(confidence_parts) / len(confidence_parts), 3) if confidence_parts else None

        # Limitations – detect missing key sections.
        limitations = []
        if not sources:
            limitations.append("No source data available")
        if not metrics:
            limitations.append("Metrics unavailable")
        if not generated_explanation:
            limitations.append("Explanation could not be generated")

        seed = f"{scope_type}:{scope}:{category}:{title}:{period_start}:{period_end}"
        insight_id = hashlib.sha256(seed.encode("utf-8")).hexdigest()
        return {
            "insight_id": insight_id,
            "scope_type": scope_type,
            "scope": scope,
            "category": category,
            "title": title,
            "explanation": generated_explanation,
            "period_start": period_start,
            "period_end": period_end,
            "importance": importance,
            "metrics": metrics,
            "sources": sources,
            "confidence": confidence,
            "limitations": limitations,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "disclaimer": "Observation derived from available data; it is not investment advice.",
        }
        seed = f"{scope_type}:{scope}:{category}:{title}:{period_start}:{period_end}"
        insight_id = hashlib.sha256(seed.encode("utf-8")).hexdigest()
        return {
            "insight_id": insight_id,
            "scope_type": scope_type,
            "scope": scope,
            "category": category,
            "title": title,
            "explanation": explanation,
            "period_start": period_start,
            "period_end": period_end,
            "importance": importance,
            "metrics": metrics,
            "sources": sources,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "disclaimer": "Observation derived from available data; it is not investment advice.",
        }

    def company_insights(
        self,
        symbol: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict]:
        symbol = symbol.strip().upper()
        overview = self.company_sector.company_overview(symbol, start_date, end_date)
        period_start = start_date.isoformat() if start_date else None
        period_end = end_date.isoformat() if end_date else None
        sentiment = overview["sentiment"]
        trend = sentiment["trend"]
        insights: list[dict] = []
        news_sources = []
        news = self.company_sector._news_for_symbols([symbol], start_date, end_date)
        if not news.empty:
            period_start, period_end = self._date_bounds(news, start_date, end_date)
            news_sources = [
                {
                    "type": "news",
                    "fingerprint": str(row.get("fingerprint") or ""),
                    "title": str(row.get("title") or ""),
                    "url": str(row.get("url") or "") or None,
                    "published_at": str(row.get("published_at") or "") or None,
                }
                for row in news.head(20).to_dict("records")
            ]

        if len(trend) >= 4:
            mid = len(trend) // 2
            first = sum(item["average_score"] for item in trend[:mid]) / mid
            last = sum(item["average_score"] for item in trend[mid:]) / (len(trend) - mid)
            change = last - first
            if change >= 0.15:
                insights.append(self._insight(
                    scope_type="company",
                    scope=symbol,
                    category="Positive news momentum",
                    title=f"{symbol} shows a positive sentiment shift",
                    explanation=f"The mean sentiment score changed from {first:.2f} to {last:.2f} across the available trend.",
                    period_start=period_start,
                    period_end=period_end,
                    importance="High" if change >= 0.30 else "Medium",
                    metrics={"first_half_average": round(first, 6), "second_half_average": round(last, 6), "change": round(change, 6)},
                    sources=news_sources,
                ))
            elif change <= -0.15:
                insights.append(self._insight(
                    scope_type="company",
                    scope=symbol,
                    category="Negative sentiment shift",
                    title=f"{symbol} shows a negative sentiment shift",
                    explanation=f"The mean sentiment score changed from {first:.2f} to {last:.2f} across the available trend.",
                    period_start=period_start,
                    period_end=period_end,
                    importance="High" if change <= -0.30 else "Medium",
                    metrics={"first_half_average": round(first, 6), "second_half_average": round(last, 6), "change": round(change, 6)},
                    sources=news_sources,
                ))

        events = overview["events"]
        high_events = 0
        event_sources = []
        try:
            event_frame = self.store.read_financial_events(symbol=symbol)
            if not event_frame.empty:
                high_events = int(event_frame["importance"].fillna("").eq("High").sum())
                event_sources = [
                    {
                        "type": "financial_event",
                        "event_id": str(row.get("event_id") or ""),
                        "event_type": str(row.get("event_type") or ""),
                        "importance": str(row.get("importance") or ""),
                        "event_date": str(row.get("event_date") or "") or None,
                        "article_id": str(row.get("article_id") or "") or None,
                    }
                    for row in event_frame.head(20).to_dict("records")
                ]
        except Exception:
            event_sources = []
        if high_events >= 3:
            insights.append(self._insight(
                scope_type="company",
                scope=symbol,
                category="High volume of important events",
                title=f"{symbol} has {high_events} high-importance events",
                explanation=f"The stored event analysis contains {high_events} events classified as High.",
                period_start=period_start,
                period_end=period_end,
                importance="High",
                metrics={"high_importance_events": high_events, "events_total": sum(item["count"] for item in events)},
                sources=event_sources,
            ))

        technical = overview["technical"]
        close = self._safe_float(technical["latest_close"])
        sma50 = self._safe_float(technical["sma_50"])
        rsi = self._safe_float(technical["rsi_14"])
        volatility = self._safe_float(technical["historical_volatility"])
        if close is not None and sma50 is not None:
            distance = (close - sma50) / abs(sma50) if sma50 else 0.0
            if abs(distance) >= 0.02:
                direction = "above" if distance > 0 else "below"
                insights.append(self._insight(
                    scope_type="company",
                    scope=symbol,
                    category="Technical trend observation",
                    title=f"{symbol} close is {direction} SMA 50",
                    explanation=f"The latest close is {abs(distance):.1%} {direction} the latest SMA 50.",
                    period_start=period_start,
                    period_end=period_end,
                    importance="Medium",
                    metrics={"latest_close": close, "sma_50": sma50, "distance": round(distance, 6), "rsi_14": rsi},
                    sources=[{"type": "market_indicators", "symbol": symbol, "model": "econpulse-indicators-v1"}],
                ))
        if volatility is not None:
            if volatility >= 0.50:
                insights.append(self._insight(
                    scope_type="company",
                    scope=symbol,
                    category="Volatility increase",
                    title=f"{symbol} shows elevated annualized historical volatility",
                    explanation=f"The latest 20-day annualized historical volatility is {volatility:.1%}.",
                    period_start=period_start,
                    period_end=period_end,
                    importance="Medium",
                    metrics={"historical_volatility": volatility},
                    sources=[{"type": "market_indicators", "symbol": symbol, "model": "econpulse-indicators-v1"}],
                ))
        if sentiment["average_score"] is not None and technical["daily_return"] is not None:
            sentiment_average = float(sentiment["average_score"])
            daily_return = float(technical["daily_return"])
            if (sentiment_average >= 0.20 and daily_return < -0.01) or (sentiment_average <= -0.20 and daily_return > 0.01):
                insights.append(self._insight(
                    scope_type="company",
                    scope=symbol,
                    category="Sentiment/market divergence",
                    title=f"{symbol} shows a possible sentiment/market divergence",
                    explanation="The available sentiment average and latest daily market return point in opposite directions.",
                    period_start=period_start,
                    period_end=period_end,
                    importance="Medium",
                    metrics={"average_sentiment": sentiment_average, "daily_return": daily_return},
                    sources=[
                        *news_sources[:5],
                        {"type": "market", "symbol": symbol, "metric": "daily_return"},
                    ],
                ))
        return insights

    def sector_insights(
        self,
        sector: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict]:
        overview = self.company_sector.sector_overview(sector, start_date, end_date)
        period_start = start_date.isoformat() if start_date else None
        period_end = end_date.isoformat() if end_date else None
        trend = overview["sentiment"]["trend"]
        insights: list[dict] = []
        if len(trend) >= 4:
            mid = len(trend) // 2
            first = sum(item["average_score"] for item in trend[:mid]) / mid
            last = sum(item["average_score"] for item in trend[mid:]) / (len(trend) - mid)
            change = last - first
            if abs(change) >= 0.15:
                direction = "increased" if change > 0 else "decreased"
                insights.append(self._insight(
                    scope_type="sector",
                    scope=sector,
                    category="Significant sector sentiment change",
                    title=f"{sector} sector sentiment {direction}",
                    explanation=f"The mean sector sentiment changed from {first:.2f} to {last:.2f}.",
                    period_start=period_start,
                    period_end=period_end,
                    importance="High" if abs(change) >= 0.30 else "Medium",
                    metrics={"first_half_average": round(first, 6), "second_half_average": round(last, 6), "change": round(change, 6)},
                    sources=[{"type": "sector_sentiment", "sector": sector, "company_count": overview["company_count"], "news_count": overview["news_count"]}],
                ))

        ranked = [item for item in overview["companies"] if item["average_sentiment"] is not None]
        if ranked:
            best = max(ranked, key=lambda item: item["average_sentiment"])
            worst = min(ranked, key=lambda item: item["average_sentiment"])
            insights.append(self._insight(
                scope_type="sector",
                scope=sector,
                category="Company comparison",
                title=f"{best['symbol']} has the strongest available sentiment in {sector}",
                explanation=f"Among companies with available annotations, {best['symbol']} averages {best['average_sentiment']:.2f} versus {worst['symbol']} at {worst['average_sentiment']:.2f}.",
                period_start=period_start,
                period_end=period_end,
                importance="Medium",
                metrics={"highest_sentiment_symbol": best["symbol"], "highest_sentiment": best["average_sentiment"], "lowest_sentiment_symbol": worst["symbol"], "lowest_sentiment": worst["average_sentiment"]},
                sources=[{"type": "company_intelligence", "sector": sector, "symbols": [item["symbol"] for item in ranked]}],
            ))
        return insights

    def overview(
        self,
        sector: str | None = None,
        symbol: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> dict:
        metadata = self.store.read_metadata()
        if sector:
            metadata = metadata.loc[metadata["sector"].astype("string").str.lower() == sector.lower()]
        if symbol:
            metadata = metadata.loc[metadata["symbol"].astype("string").str.upper() == symbol.upper()]

        symbols = metadata["symbol"].dropna().astype("string").str.upper().tolist()
        company_overviews = [
            self.company_sector.company_overview(item, start_date, end_date)
            for item in symbols
        ]

        news = self.store.read_news()
        if not news.empty:
            if start_date:
                news = news.loc[pd.to_datetime(news["published_at"], utc=True, errors="coerce") >= pd.Timestamp(start_date, tz="UTC")]
            if end_date:
                news = news.loc[pd.to_datetime(news["published_at"], utc=True, errors="coerce") <= pd.Timestamp(end_date, tz="UTC")]
            if symbols:
                news = news.loc[
                    news["symbol"].fillna("").astype("string").str.upper().isin(symbols)
                    | news["query"].fillna("").astype("string").str.upper().isin(symbols)
                ]

        events = pd.DataFrame()
        if hasattr(self.store, "read_financial_events"):
            events = self.store.read_financial_events(
                symbol=symbol.upper() if symbol else None,
                sector=sector,
                start_date=start_date.isoformat() if start_date else None,
                end_date=end_date.isoformat() if end_date else None,
            )

        news_distribution = {"positive": 0, "negative": 0, "neutral": 0, "unannotated": 0}
        if not news.empty:
            labels = news["sentiment_label"].fillna("").astype("string").str.lower() if "sentiment_label" in news else pd.Series([""] * len(news))
            news_distribution["positive"] = int(labels.isin(["positive", "pos"]).sum())
            news_distribution["negative"] = int(labels.isin(["negative", "neg"]).sum())
            news_distribution["neutral"] = int(labels.isin(["neutral", "neutre"]).sum())
            news_distribution["unannotated"] = int((~labels.isin(["positive", "pos", "negative", "neg", "neutral", "neutre"])).sum())

        scores = [
            item["sentiment"]["average_score"]
            for item in company_overviews
            if item["sentiment"]["average_score"] is not None
        ]
        average_sentiment = round(sum(scores) / len(scores), 6) if scores else None
        event_distribution = (
            events["event_type"].fillna("Other").value_counts().to_dict()
            if not events.empty
            else {}
        )
        high_events = (
            int(events["importance"].fillna("").eq("High").sum())
            if not events.empty
            else 0
        )
        important_event_rows = []
        if not events.empty:
            important_events_frame = events.loc[
                events["importance"].fillna("").eq("High")
            ].head(20)
            important_event_rows = important_events_frame.where(
                pd.notna(important_events_frame),
                None,
            ).to_dict("records")
        sector_sentiment = [
            {
                "sector": sector_name,
                "average_sentiment": item["sentiment"]["average_score"],
            }
            for sector_name, item in (
                (item_sector, self.company_sector.sector_overview(item_sector, start_date, end_date))
                for item_sector in metadata["sector"].dropna().astype("string").unique().tolist()
            )
        ]

        global_trend: dict[str, float] = {}
        if not news.empty:
            trend_news = news.copy()
            trend_news["date"] = pd.to_datetime(trend_news["published_at"], utc=True, errors="coerce").dt.strftime("%Y-%m-%d")
            trend_news["score"] = [
                self.company_sector._sentiment_summary(
                    pd.DataFrame([row])
                )["average_score"]
                for row in trend_news.to_dict("records")
            ]
            grouped = trend_news.dropna(subset=["date", "score"]).groupby("date")["score"].mean()
            global_trend = {str(index): round(float(value), 6) for index, value in grouped.items()}

        insights: list[dict] = []
        for item in symbols:
            insights.extend(self.company_insights(item, start_date, end_date))
        for sector_name in sector_sentiment:
            insights.extend(self.sector_insights(sector_name["sector"], start_date, end_date))

        period_start, period_end = self._date_bounds(news, start_date, end_date)
        return {
            "company_overview": [
                {
                    "symbol": item["profile"].get("symbol"),
                    "name": item["profile"].get("name"),
                    "sector": item["profile"].get("sector"),
                    "news_count": item["news_count"],
                    "average_sentiment": item["sentiment"]["average_score"],
                    "event_count": sum(event["count"] for event in item["events"]),
                    "latest_close": item["technical"]["latest_close"],
                    "rsi_14": item["technical"]["rsi_14"],
                }
                for item in company_overviews
            ],
            "sentiment_overview": {
                "average_score": average_sentiment,
                "positive": news_distribution["positive"],
                "negative": news_distribution["negative"],
                "neutral": news_distribution["neutral"],
                "unannotated": news_distribution["unannotated"],
                "trend": [{"date": key, "average_score": value} for key, value in global_trend.items()],
            },
            "events_summary": {
                "total": int(len(events)),
                "high_importance": high_events,
                "distribution": event_distribution,
                "important_events": important_event_rows,
            },
            "sector_context": sector_sentiment,
            "market_indicators": {
                "companies": [
                    {
                        "symbol": item["profile"].get("symbol"),
                        "latest_close": item["technical"]["latest_close"],
                        "rsi_14": item["technical"]["rsi_14"],
                        "sma_20": item["technical"]["sma_20"],
                        "sma_50": item["technical"]["sma_50"],
                        "historical_volatility": item["technical"]["historical_volatility"],
                    }
                    for item in company_overviews
                ]
            },
            "key_insights": sorted(
                insights,
                key=lambda item: {"High": 0, "Medium": 1, "Low": 2}.get(item["importance"], 3),
            ),
            "source_references": [
                {"type": "news", "count": int(len(news))},
                {"type": "financial_events", "count": int(len(events))},
                {"type": "market_indicators", "count": len(company_overviews)},
                {"type": "metadata", "count": len(metadata)},
            ],
            "period": {"start": period_start, "end": period_end},
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "kpis": {
                "companies_tracked": len(symbols),
                "news_analyzed": int(len(news)),
                "average_sentiment": average_sentiment,
                "events_detected": int(len(events)),
                "important_events": high_events,
                "companies_with_sentiment_changes": sum(
                    1
                    for item in company_overviews
                    if len(item["sentiment"]["trend"]) >= 2
                    and item["sentiment"]["trend"][-1]["average_score"] != item["sentiment"]["trend"][0]["average_score"]
                ),
            },
        }
