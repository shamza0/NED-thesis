"""Pipeline orchestration tests with the LLM mocked out (no Ollama needed)."""
import pytest
from core import config, pipeline
from core.llm import QueryPlan
from core.db import QueryError

pytestmark = pytest.mark.skipif(not config.DB_PATH.exists(), reason="DB not generated")


def _plan(sql, hint="stat"):
    return QueryPlan(reasoning="r", sql=sql, chart_hint=hint, title="t")


@pytest.fixture(autouse=True)
def _tmp_trace(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TRACE_LOG", tmp_path / "trace.jsonl")


def test_happy_path_records_chart_kind(monkeypatch):
    monkeypatch.setattr(pipeline, "generate",
                        lambda q, model=None, repair_context=None: (_plan("SELECT COUNT(*) AS total_orders FROM orders"), 0.1))
    res = pipeline.ask("how many orders?")
    assert res.chart_kind == "stat" and res.hint_overridden is False and not res.retried


def test_retry_then_success(monkeypatch):
    calls = []

    def fake(q, model=None, repair_context=None):
        calls.append(repair_context)
        sql = "SELECT COUNT(*) AS n FROM orders" if repair_context else "SELECT COUNT(*) AS n FROM orders WHERE bogus_col = 1"
        return _plan(sql), 0.1

    monkeypatch.setattr(pipeline, "generate", fake)
    res = pipeline.ask("q")
    assert res.retried and len(calls) == 2 and calls[1] is not None


def test_second_failure_is_logged_and_raised(monkeypatch):
    monkeypatch.setattr(pipeline, "generate",
                        lambda q, model=None, repair_context=None: (_plan("SELECT COUNT(*) AS n FROM orders WHERE bogus_col = 1"), 0.1))
    with pytest.raises(QueryError):
        pipeline.ask("q")
    assert config.TRACE_LOG.read_text().strip()   # failure was written to the trace
