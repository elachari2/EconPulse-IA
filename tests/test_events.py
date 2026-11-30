from datetime import date

from econpulse.config import Settings
from econpulse.intelligence.events import EventDetectionService, HeuristicEventProvider
from econpulse.pipeline import EconPulsePipeline


def test_heuristic_detects_supported_events():
    provider = HeuristicEventProvider()
    matches = provider.detect(
        "Apple announces acquisition and CEO change",
        "The company completed a strategic acquisition.",
    )

    types = {match[0] for match in matches}
    assert "Acquisition" in types
    assert "CEO Change" in types
    assert all(match[1] >= 0.75 for match in matches)


def test_missing_text_produces_no_event():
    service = EventDetectionService(store=None, provider=HeuristicEventProvider())

    assert service.analyze_article({"title": "", "description": "", "fingerprint": "empty"}) == []


def test_event_persistence_and_reanalysis(tmp_path):
    settings = Settings(
        news_provider="mock",
        market_provider="mock",
        database_path=tmp_path / "econpulse.db",
    )
    pipeline = EconPulsePipeline(settings)
    pipeline.collect(["AAPL"], date(2026, 1, 1), date(2026, 1, 2))
    store = pipeline.store

    news = store.read_news()
    article = news.iloc[0].to_dict()
    article["title"] = "Apple announces earnings and dividend"
    article["description"] = "Quarterly results include a dividend."

    service = EventDetectionService(store)
    events = service.analyze_article(article)

    assert {event.event_type for event in events} >= {"Earnings", "Dividend"}
    assert all(event.importance in {"Low", "Medium", "High"} for event in events)
    assert all(0 <= event.confidence <= 1 for event in events)

    frame = store.read_financial_events(category="Earnings")
    assert len(frame) >= 1

    reanalyzed = service.analyze_article(article, reanalyze=True)
    assert len(reanalyzed) == len(events)
