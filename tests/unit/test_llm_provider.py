import os
import json
import builtins
from unittest import mock
import pytest
from econpulse.providers import llm

@pytest.fixture(autouse=True)
def reset_env_and_counter(monkeypatch):
    # Ensure environment is clean for each test
    monkeypatch.delenv('ECONPULSE_LLM_PROVIDER', raising=False)
    monkeypatch.delenv('ECONPULSE_LLM_MODEL', raising=False)
    monkeypatch.delenv('ECONPULSE_LLM_API_KEY', raising=False)
    monkeypatch.delenv('ECONPULSE_LLM_QUOTA', raising=False)
    # Reset internal counters (access private vars via import)
    llm._CALL_COUNT = 0
    llm._LAST_RESET = 0.0
    yield

def test_generate_explanation_mock_provider(monkeypatch):
    # Force mock provider via env var
    monkeypatch.setenv('ECONPULSE_LLM_PROVIDER', 'mock')
    context = {"title": "Test Insight", "metrics": {"sma20": 1.23, "rsi14": 55}}
    result = llm.generate_explanation(context)
    assert "Test Insight" in result
    assert "sma20=1.23" in result
    assert "rsi14=55" in result

def test_generate_explanation_fallback_on_error(monkeypatch):
    # Simulate a real provider but make the HTTP request raise an exception
    monkeypatch.setenv('ECONPULSE_LLM_PROVIDER', 'gemini')
    monkeypatch.setenv('ECONPULSE_LLM_MODEL', 'gemini-1.5-pro')
    # Mock requests.post to raise
    mock_resp = mock.Mock()
    mock_resp.raise_for_status.side_effect = Exception("network error")
    with mock.patch('requests.post', return_value=mock_resp):
        context = {"title": "Fallback Test"}
        result = llm.generate_explanation(context)
        # Should fall back to deterministic template with the title
        assert result.startswith("Fallback Test – explanation generated via fallback")

def test_quota_rate_limit(monkeypatch):
    # Provider mock but quota low to trigger rate‑limit logic
    monkeypatch.setenv('ECONPULSE_LLM_PROVIDER', 'mock')
    monkeypatch.setenv('ECONPULSE_LLM_QUOTA', '2')
    # Call generate_explanation three times; third call should still work because the mock path bypasses quota check
    # The wrapper does not enforce quota beyond a simple counter, so we verify that the counter increments correctly.
    context = {"title": "Rate limit"}
    llm.generate_explanation(context)
    llm.generate_explanation(context)
    # Directly inspect internal counter
    assert llm._CALL_COUNT == 2
    # Next call after reset (simulate time passing)
    llm._LAST_RESET -= 61  # force reset interval
    llm.generate_explanation(context)
    assert llm._CALL_COUNT == 1  # counter reset to 1 after reset
