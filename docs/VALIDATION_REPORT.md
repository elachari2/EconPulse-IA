# Phase 2 Validation Report

Validation performed on 2026-11-23 in the project workspace. This report
records commands and results observed during the repository cleanup and Docker
publication preparation. It does not claim that external APIs were exercised.

## 1. Dataset audit

The three CSV files are included at `data/EconPulse_AI_Dataset/` and are
referenced by the default configuration, tests, and Docker Compose volume.
The files contain synthetic data, as indicated by their source README and the
`SYNTHETIC` label in all 600 news rows.

| File | Rows | Columns |
| --- | ---: | ---: |
| `companies.csv` | 10 | 6 |
| `financial_news.csv` | 600 | 11 |
| `market_prices.csv` | 2,600 | 7 |

Automated dataset tests confirm the shapes, ticker references, missing-value
checks, and basic price/volume checks. A Docker FULL run read all 600 news rows
and 2,600 market rows using the included files.

## 2. Collection and processing

Implemented adapters: CSV/dataset, mock, NewsAPI, Finnhub, and yfinance.
Only the CSV FULL path was exercised end to end in the Docker run below.
Provider API adapters are implemented/configurable, but their live services
were not called in this validation; credentials were not used.

Observed FULL run:

- Mode: `FULL`; universe: 10 companies loaded from `companies.csv`.
- News: 600 read, 600 valid before deduplication, 598 accepted after
  deduplication, 2 duplicate rows.
- Market: 2,600 read and accepted.
- Invalid/rejected rows: 0; quarantined rows for this run: 0.
- Stored count reported by the pipeline: 3,198.
- Final CLI status: `SUCCESS`.

The CSV contents remain unchanged. The pipeline stores provider payloads
separately in `raw_news` and `raw_market`.

## 3. PostgreSQL and repeat-run evidence

Docker PostgreSQL 16 was rebuilt/recreated and reported healthy. The app
container completed with exit code 0. A second `docker compose run --rm app`
performed another FULL import.

| Table | After first FULL run | After second FULL run |
| --- | ---: | ---: |
| `metadata` | 10 | 10 |
| `news` | 601 | 601 |
| `market` | 2,609 | 2,609 |
| `raw_news` | 603 | 603 |
| `raw_market` | 2,612 | 2,612 |
| `quarantine` | 7 | 7 |
| `executions` | 22 | 23 |

The business and raw-data counts remained unchanged on the second run;
`executions` increased by one as expected. The totals include data predating
these two runs: compared with the current CSV import, there are 3 additional
news rows, 9 additional market rows, 3 additional raw-news payloads, and 12
additional raw-market payloads. Quarantine rows include prior integration
test inserts and are not invalid rows from these FULL imports.

The PostgreSQL schema has primary/unique keys for metadata, news, and market.
Both `fk_news_symbol` and `fk_market_symbol` were present in PostgreSQL.
Integration tests exercise those constraints and idempotent data loading.

## 4. Tests and commands

Commands executed:

```powershell
python -m compileall -q econpulse tests
python -m pytest tests -q
$env:ECONPULSE_RUN_POSTGRES_TESTS = "1"
python -m pytest tests -q
docker compose up -d --build
docker compose ps -a
docker compose logs --no-color app
docker compose run --rm app
```

Observed results:

- `compileall`: passed.
- Local test run: 21 passed, 3 PostgreSQL tests skipped.
- PostgreSQL-enabled test run: 24 passed.
- Docker Compose build and startup: passed.
- PostgreSQL health check: healthy.
- Docker app import: exited with code 0; second FULL import also completed.

The test suite covers provider factories, HTTP retry/quota behavior, CSV
loading, cleaning and OHLCV validation, news enrichment/deduplication,
pipeline behavior, PostgreSQL keys, quarantine insertion, and repeat imports.
The PostgreSQL suite uses a real local PostgreSQL container when enabled.

Not covered by automated tests:

- Transaction rollback under a forced mid-pipeline database failure.
- Automated PostgreSQL restart/persistence test.
- Complete mocked API response scenarios for NewsAPI, Finnhub, and yfinance.
- Live API calls with valid provider keys.

Pytest emitted one deprecation warning from an installed third-party AnyIO
plugin (`CallSpec2` alias); the project tests still passed.

## 5. CLI demonstration

The Docker CLI output displayed the source, `FULL` mode, read counts,
accepted counts, duplicates, rejected rows, quarantine count, stored count,
errors, and final status. For the verified run these were 600 news rows read,
2,600 market rows read, 598 news and 2,600 market rows accepted, 2 duplicates,
0 rejected, 0 quarantined, 3,198 reported stored, and `SUCCESS`.

## 6. Security and publication checks

- `.env` and other environment files are ignored by Git; `.env.example`
  contains placeholders only.
- Docker Compose requires `POSTGRES_PASSWORD` from the local ignored `.env`.
- `.dockerignore` excludes environment files, local databases, caches, and
  the data directory from the build context; the synthetic dataset is mounted
  read-only at runtime.
- The repository had no local commits and `git ls-remote --heads origin`
  returned no branches at audit time, so there is no local Git history to scan
  for previously committed secrets.
- No real API key or token was found in the candidate source/configuration
  files. API calls were not made.
- Local SQLite files were retained and ignored rather than deleted because
  their contents may be useful to the workspace owner.

## 7. Known limitations and verdict

The sample data is synthetic and not appropriate for financial decisions.
Live provider behavior, terms, quotas, and credentials must be verified
separately before production use. PostgreSQL integration tests require a
running PostgreSQL instance and explicit opt-in.

**Verdict: PHASE 2 VALIDATED WITH RESERVATIONS.** The CSV-to-PostgreSQL FULL
pipeline, repeat-run idempotence, Docker startup, and enabled test suite were
verified. The reservations are the unverified live API integrations and the
automated transaction rollback/restart scenarios listed above.
