from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Iterable

import pandas as pd

logger = logging.getLogger("econpulse.events")


EVENT_PATTERNS = {
    "Earnings": (r"\b(earnings|quarterly results|revenue|profit|loss|guidance)\b", "earnings"),
    "Acquisition": (r"\b(acquires?|acquisition|to acquire|bought)\b", "acquisition"),
    "Merger": (r"\b(merger|merges?|combined company)\b", "merger"),
    "Partnership": (r"\b(partnership|partner(s)? with|strategic alliance)\b", "partnership"),
    "Product Launch": (r"\b(product launch|launches?|unveils?|introduced)\b", "product launch"),
    "Regulatory": (r"\b(regulatory|regulation|approved|approval|fda|sec)\b", "regulatory"),
    "Lawsuit": (r"\b(lawsuit|sues?|sued|litigation|court)\b", "lawsuit"),
    "CEO Change": (r"\b(ceo|chief executive).*(appoint|resign|steps down|change)|new ceo\b", "CEO change"),
    "Layoffs": (r"\b(layoffs?|cuts jobs|job cuts|redundancies)\b", "layoffs"),
    "Expansion": (r"\b(expansion|expands?|new market|new factory|opens?\s+\w+\s+(office|plant|facility))\b", "expansion"),
    "Bankruptcy": (r"\b(bankruptcy|bankrupt|chapter 11|insolvency)\b", "bankruptcy"),
    "Investment": (r"\b(investment|invests?|funding|capital injection)\b", "investment"),
    "Dividend": (r"\b(dividend|payout|distribution)\b", "dividend"),
    "Stock Buyback": (r"\b(buyback|repurchase|share repurchase)\b", "stock buyback"),
}

HIGH_IMPORTANCE = re.compile(
    r"\b(bankruptcy|lawsuit|acquisition|merger|chapter 11|ceo|layoffs?|fda|sec|earnings)\b",
    re.IGNORECASE,
)
MEDIUM_IMPORTANCE = re.compile(
    r"\b(partnership|regulatory|expansion|investment|dividend|product launch|buyback)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DetectedEvent:
    article_id: str
    fingerprint: str
    company: str | None
    symbol: str | None
    sector: str | None
    event_type: str
    event_description: str
    summary: str
    importance: str
    extracted_entities: dict[str, list[str]]
    source: str | None
    event_date: str | None
    analysis_timestamp: str
    provider: str
    model: str
    confidence: float
    status: str = "completed"
    error_message: str | None = None


class HeuristicEventProvider:
    provider = "heuristic"
    model = "econpulse-rule-v1"

    def detect(self, title: str, description: str = "") -> list[tuple[str, float, str]]:
        text = " ".join(part for part in (title, description) if part).strip()
        if len(text) < 8:
            return []
        matches: list[tuple[str, float, str]] = []
        for event_type, (pattern, _) in EVENT_PATTERNS.items():
            found = re.search(pattern, text, re.IGNORECASE)
            if found:
                matches.append((event_type, 0.75, found.group(0)))
        return matches


class EventDetectionService:
    def __init__(self, store, provider: HeuristicEventProvider | None = None):
        self.store = store
        self.provider = provider or HeuristicEventProvider()

    @staticmethod
    def _text(row: dict) -> str:
        return " ".join(
            str(row.get(field) or "").strip()
            for field in ("title", "description", "content")
            if str(row.get(field) or "").strip()
        )

    @staticmethod
    def _entities(text: str) -> dict[str, list[str]]:
        amounts = sorted(set(re.findall(r"\b(?:US\$|\$|€|£)\s?[0-9][0-9,.]*(?:\s?(?:million|billion|trillion))?\b", text, re.I)))
        percentages = sorted(set(re.findall(r"\b\d+(?:\.\d+)?%\b", text)))
        dates = sorted(set(re.findall(r"\b(?:\d{4}-\d{2}-\d{2}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4})\b", text, re.I)))
        return {"amounts": amounts, "percentages": percentages, "dates": dates}

    @staticmethod
    def _importance(text: str) -> str:
        if HIGH_IMPORTANCE.search(text):
            return "High"
        if MEDIUM_IMPORTANCE.search(text):
            return "Medium"
        return "Low"

    def analyze_article(self, article: dict, reanalyze: bool = False) -> list[DetectedEvent]:
        title = str(article.get("title") or "").strip()
        description = str(article.get("description") or "").strip()
        text = self._text(article)
        if not text:
            logger.warning("No text available for article %s", article.get("fingerprint"))
            return []

        matches = self.provider.detect(title, description)
        now = datetime.now(timezone.utc).isoformat()
        results: list[DetectedEvent] = []
        article_id = str(article.get("fingerprint") or article.get("provider_id") or "")
        symbol = str(article.get("symbol") or article.get("query") or "") or None
        company = str(article.get("name") or article.get("company_name") or "") or None
        if company is None and symbol and hasattr(self.store, "read_metadata"):
            try:
                metadata = self.store.read_metadata()
                metadata_matches = metadata.loc[metadata["symbol"].astype("string") == symbol]
                if not metadata_matches.empty:
                    company = str(metadata_matches.iloc[0].get("name") or "") or None
            except Exception:
                logger.exception("Could not resolve company metadata for symbol %s", symbol)
        for event_type, confidence, matched_text in matches:
            description_text = matched_text
            summary = text[:240].strip()
            results.append(
                DetectedEvent(
                    article_id=article_id,
                    fingerprint=article_id,
                    company=company,
                    symbol=symbol,
                    sector=str(article.get("sector") or "") or None,
                    event_type=event_type,
                    event_description=f"Detected {event_type.lower()} reference: {description_text}",
                    summary=summary,
                    importance=self._importance(text),
                    extracted_entities=self._entities(text),
                    source=str(article.get("source") or "") or None,
                    event_date=str(article.get("published_at") or "") or None,
                    analysis_timestamp=now,
                    provider=self.provider.provider,
                    model=self.provider.model,
                    confidence=confidence,
                )
            )
        if reanalyze:
            self.store.delete_financial_events(article_id)
        if results:
            self.store.upsert_financial_events(results)
        return results

    def analyze_news(self, news: pd.DataFrame | Iterable[dict], reanalyze: bool = False) -> list[DetectedEvent]:
        if isinstance(news, pd.DataFrame):
            rows = news.to_dict("records")
        else:
            rows = list(news)
        results: list[DetectedEvent] = []
        for row in rows:
            results.extend(self.analyze_article(row, reanalyze=reanalyze))
        return results
