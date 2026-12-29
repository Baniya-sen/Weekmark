from config import get_configs
from metrics import collector


def test_metrics_collector_records_four_golden_signals():
    collector.reset()
    collector.record("GET /account/me", 10.0, 200)
    collector.record("GET /account/me", 20.0, 200)
    collector.record("GET /account/profile", 100.0, 404)
    collector.record("POST /auth/login", 600.0, 500)

    snap = collector.snapshot()
    assert snap["total_requests"] == 4
    assert snap["requests_in_window"] == 4
    assert snap["errors"]["count_4xx"] == 1
    assert snap["errors"]["count_5xx"] == 1
    assert snap["errors"]["rate_5xx_pct"] == 25.0
    assert snap["latency_ms"]["p50"] > 0
    assert snap["latency_ms"]["p95"] >= snap["latency_ms"]["p50"]
    assert snap["status"] == "critical"
    assert len(snap["history"]) == 60
    assert snap["routes"][0]["path"] == "POST /auth/login"


def test_metrics_endpoints_and_prometheus_format(client):
    collector.reset()
    cfg = client.get("/app-config")
    assert cfg.status_code == 200

    # Unauthenticated access in non-dev returns 404 (hidden internal endpoint)
    if not get_configs().is_dev:
        assert client.get("/api/internal/metrics").status_code == 404
        assert client.get("/metrics").status_code == 404
    else:
        res = client.get("/api/internal/metrics")
        assert res.status_code == 200
        body = res.json()
        assert "latency_ms" in body
        assert "traffic_rps" in body
        assert "errors" in body
        assert "db_pool" in body
        assert any(r["path"] == "GET /app-config" for r in body["routes"])

        prom = client.get("/metrics")
        assert prom.status_code == 200
        assert "weekmark_http_requests_total" in prom.text
        assert "weekmark_http_latency_ms" in prom.text
        assert "weekmark_db_pool_connections" in prom.text


def test_metrics_polling_paths_are_excluded_from_counts(client):
    collector.reset()
    if get_configs().is_dev:
        client.get("/api/internal/metrics")
        client.get("/metrics")
        snap = collector.snapshot()
        assert snap["total_requests"] == 0
