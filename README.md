# EconPulse AI

## 1. Project Overview

EconPulse AI is a modular Python data pipeline for collecting and preparing
financial news, market prices, and company metadata. This repository covers
Phase 2: data ingestion, validation, cleaning, enrichment, and persistence.

## 2. Main Features

- CSV demonstration data with `SAMPLE` and `FULL` modes.
- NewsAPI, Finnhub, and yfinance provider adapters.
- Mock providers for offline demonstrations and tests.
- Date/ticker normalization, duplicate detection, and OHLCV validation.
- SQLite for local runs and PostgreSQL for Docker-based persistence.
- Raw payload retention and PostgreSQL quarantine for invalid rows.

## 3. Architecture

```text
CSV / API providers
        -> collection pipeline
        -> validation and cleaning
        -> company enrichment and deduplication
        -> raw, quarantine, and normalized storage
```

Provider selection and database configuration are supplied through
environment variables or CLI options.

## 4. Technology Stack

Python 3.10+, pandas, requests, python-dotenv, psycopg 3, pytest, Docker Compose,
NewsAPI, Finnhub, and the optional yfinance package.

## 5. Project Structure

```text
econpulse/             Application, providers, processing, storage, and CLI
tests/                 Unit and opt-in PostgreSQL integration tests
data/EconPulse_AI_Dataset/
                       Synthetic CSV demonstration dataset
docs/                  Phase 2 tickets and validation report
compose.yaml           PostgreSQL and pipeline services
```

## 6. Prerequisites

- Windows 10/11 with PowerShell.
- Python 3.10 or later and pip.
- Docker Desktop with the Compose plugin for PostgreSQL runs.
- API keys only when using NewsAPI or Finnhub; mock and CSV runs need none.

Run commands from the repository root.

## 7. Installation

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[yfinance,dev]"
Copy-Item .env.example .env
```

The checked-in dataset is included under `data/EconPulse_AI_Dataset`; no
external dataset path is required.

## 8. Environment Configuration

Edit the ignored `.env` file for local settings. `.env.example` contains
placeholders only. Set `POSTGRES_PASSWORD` to a local password before using
Docker or PostgreSQL integration tests; do not commit `.env`.

Key settings:

- `ECONPULSE_NEWS_PROVIDER`: `mock`, `dataset`, `newsapi`, or `finnhub`.
- `ECONPULSE_MARKET_PROVIDER`: `mock`, `dataset`, or `yfinance`.
- `ECONPULSE_NEWSAPI_API_KEY` / `ECONPULSE_FINNHUB_API_KEY`.
- `ECONPULSE_DATASET_DIR`, `ECONPULSE_DATASET_MODE`, and
  `ECONPULSE_DATASET_SAMPLE_SIZE`.
- `ECONPULSE_DATABASE_URL` or `ECONPULSE_DATABASE_PATH`.
- `POSTGRES_PASSWORD` and `ECONPULSE_TEST_DATABASE_URL` for PostgreSQL.

## 9. Running with Docker

After setting `POSTGRES_PASSWORD` in `.env`:

```powershell
docker compose up -d --build
docker compose ps -a
docker compose logs app
```

The app service performs a FULL import of the included synthetic dataset and
then exits. PostgreSQL remains running, and its data is stored in the
`econpulse_postgres_data` Docker volume.

## 10. Running with Local CSV Dataset

Use SQLite for a local run:

```powershell
python -m econpulse.cli --universe ALL --start 2025-11-24 --end 2026-11-20 --news-provider dataset --market-provider dataset --dataset-mode FULL --database data/econpulse-demo.db
```

Use `--dataset-mode SAMPLE` and `--dataset-sample-size 100` for a smaller
demonstration. `ALL` reads the ticker universe from `companies.csv`. The CLI
prints source, mode, read/accepted/duplicate/rejected/quarantined/stored
counts, and execution status.

## 11. Running Tests

```powershell
python -m compileall -q econpulse tests
python -m pytest tests -q
```

PostgreSQL integration tests are opt-in. Start the database with Docker and
set the test connection details in the current PowerShell session:

```powershell
$env:ECONPULSE_RUN_POSTGRES_TESTS = "1"
$env:ECONPULSE_TEST_DATABASE_URL = "postgresql://econpulse:<your-password>@localhost:5432/econpulse"
python -m pytest tests -q
```

## 12. Database Schema

PostgreSQL stores normalized rows in `metadata`, `news`, and `market`; original
provider payloads in `raw_news` and `raw_market`; invalid rows in `quarantine`;
and pipeline summaries in `executions`. News and market symbols reference
`metadata.symbol`. SQLite supports local pipeline runs.

## 13. Data Quality and Validation

The pipeline normalizes symbols and dates, checks required news fields and
URLs, and validates positive OHLC values, High/Low bounds, and non-negative
volume. Invalid rows are recorded in PostgreSQL quarantine with their source
payload and validation reason. News and market keys support idempotent
upserts; raw payloads are fingerprinted.

All three checked-in CSV files are synthetic development/test data, not real
news or financial observations. Their observed row counts are 10 companies,
600 news rows, and 2,600 market rows. Import filters and deduplication can
make accepted/stored counts smaller than rows read.

## 14. Known Limitations

- Live API calls require provider credentials and have not been validated as
  part of this repository's automated test run.
- Free plans, quotas, data history, and terms vary by provider; confirm current
  provider documentation and licensing before use.
- yfinance is an unofficial interface to Yahoo Finance and is not suitable as
  a guaranteed production data feed.
- PostgreSQL integration tests require a separately running database.
- This pipeline prepares data; it does not provide investment advice, trading,
  sentiment inference, or AI-agent functionality.

## 15. Phase 2 Scope

Phase 2 is limited to financial data collection, validation, transformation,
enrichment, deduplication, persistence, and demonstration. See
[docs/TICKETS.md](docs/TICKETS.md) and
[docs/VALIDATION_REPORT.md](docs/VALIDATION_REPORT.md) for implementation
scope and recorded validation evidence.
