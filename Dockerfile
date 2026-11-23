FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir --upgrade pip setuptools wheel

COPY pyproject.toml README.md ./
COPY econpulse ./econpulse

RUN pip install --no-cache-dir -e ".[yfinance]"

CMD ["python", "-m", "econpulse.cli", "--news-provider", "mock", "--market-provider", "mock"]
