import os
import time
import pytest
from fastapi.testclient import TestClient
from econpulse.api.app import create_app
from tests.integration.seed_test_db import seed

# Ensure the test DB URL points to the temporary postgres instance
os.environ.setdefault(
    "ECONPULSE_DATABASE_URL",
    "postgresql://econpulse:testpassword@localhost:5433/econpulse_test",
)

@pytest.fixture(scope="session", autouse=True)
def prepare_test_db():
    """Create schema (handled by PostgresStore) and seed minimal data.
    Retries in case the container is still starting.
    """
    for attempt in range(10):
        try:
            # Import inside the loop after the env is set so that the store picks the test DB.
            from econpulse.storage.postgres import PostgresStore
            # Initialise store (creates schema if missing).
            store = PostgresStore(os.getenv("ECONPULSE_DATABASE_URL"))
            # Seed data.
            seed()
            break
        except Exception as exc:  # pragma: no cover
            time.sleep(1)
    else:
        pytest.fail("Unable to connect to test PostgreSQL instance after multiple attempts")
    yield
    # Optional cleanup could truncate tables, but not required for CI.

def test_insight_generation_flow(prepare_test_db):
    client = TestClient(create_app())

    payload = {
        "scope_type": "company",
        "symbol": "AAPL",
        "start_date": "2024-01-01",
        "end_date": "2024-01-31",
    }

    # Trigger insight generation – endpoint returns 202 Accepted with a job identifier.
    resp = client.post("/api/intelligence/generate", json=payload)
    assert resp.status_code == 202, f"Unexpected status {resp.status_code}: {resp.text}"
    job_id = resp.json().get("job_id") or resp.json().get("id")
    assert job_id, "Response missing job identifier"

    # Poll the job endpoint until it reports completion (or timeout).
    for _ in range(20):
        status_resp = client.get(f"/api/intelligence/{job_id}")
        assert status_resp.status_code == 200, f"Status endpoint failed: {status_resp.text}"
        data = status_resp.json()
        if data.get("status") == "completed":
            break
        time.sleep(0.5)
    else:
        pytest.fail("Insight generation did not reach 'completed' state within expected time")

    # Verify that a row was persisted in the financial_insights table with expected fields.
    from econpulse.storage.postgres import PostgresStore
    store = PostgresStore(os.getenv("ECONPULSE_DATABASE_URL"))
    with store._connect() as conn:
        record = conn.execute(
            "SELECT confidence, limitations, insight_json FROM financial_insights WHERE insight_id = %s",
            (job_id,)
        ).fetchone()
    assert record is not None, "Insight row not found in database"
    confidence, limitations, insight_json = record
    assert isinstance(confidence, float), "Confidence should be a float"
    assert 0.0 <= confidence <= 1.0, "Confidence out of bounds"
    assert isinstance(limitations, list), "Limitations should be a JSON list"
    assert isinstance(insight_json, dict), "Insight JSON payload should be a dict"
