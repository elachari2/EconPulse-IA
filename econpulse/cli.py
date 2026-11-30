from __future__ import annotations

import argparse
from datetime import date, timedelta

from .config import Settings
from .pipeline import EconPulsePipeline


def main() -> None:
    parser = argparse.ArgumentParser(prog="econpulse")
    parser.add_argument("--universe", nargs="+", default=["AAPL", "MSFT", "NVDA"])
    parser.add_argument("--start", default=(date.today() - timedelta(days=30)).isoformat())
    parser.add_argument("--end", default=date.today().isoformat())
    parser.add_argument("--news-provider")
    parser.add_argument("--market-provider")
    parser.add_argument("--database")
    parser.add_argument("--database-url")
    parser.add_argument("--dataset-mode", choices=["SAMPLE", "FULL"])
    parser.add_argument("--dataset-sample-size", type=int)
    args = parser.parse_args()

    settings = Settings.from_env()
    if args.news_provider:
        settings = Settings(**{**settings.__dict__, "news_provider": args.news_provider})
    if args.market_provider:
        settings = Settings(**{**settings.__dict__, "market_provider": args.market_provider})
    if args.database:
        settings = Settings(**{**settings.__dict__, "database_path": args.database})
        settings = Settings(**{**settings.__dict__, "database_url": None})
    if args.database_url:
        settings = Settings(**{**settings.__dict__, "database_url": args.database_url})
    if args.dataset_mode:
        settings = Settings(**{**settings.__dict__, "dataset_mode": args.dataset_mode.upper()})
    if args.dataset_sample_size is not None:
        settings = Settings(
            **{
                **settings.__dict__,
                "dataset_sample_size": max(args.dataset_sample_size, 1),
            }
        )

    pipeline = EconPulsePipeline(settings)
    news, market, metadata = pipeline.collect(
        args.universe,
        date.fromisoformat(args.start),
        date.fromisoformat(args.end),
    )
    summary = pipeline.last_summary
    print("\nPipeline execution summary")
    print(f"Executed at: {summary['executed_at']}")
    print(f"Dataset mode: {summary['dataset_mode'] or 'N/A'}")
    print(f"News source: {summary['news_source']}")
    print(f"Market source: {summary['market_source']}")
    print(f"News rows read: {summary['news_read']}")
    print(f"Market rows read: {summary['market_read']}")
    print(f"News rows accepted: {len(news)}")
    print(f"Market rows accepted: {len(market)}")
    print(f"Duplicates detected: {summary['duplicates']}")
    print(f"Rejected: {summary['rejected']}")
    print(f"Quarantined: {summary.get('quarantined', 0)}")
    print(f"Stored: {summary['stored']}")
    print(f"News inserted/updated: {summary.get('news_inserted_or_updated', 0)}")
    print(f"Market inserted/updated: {summary.get('market_inserted_or_updated', 0)}")
    print(f"Errors: {summary['errors']}")
    print(f"Status: {'FAILED' if summary['errors'] else 'SUCCESS'}")
    print(metadata.to_string(index=False))


if __name__ == "__main__":
    main()
