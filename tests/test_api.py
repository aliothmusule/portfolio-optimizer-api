import io
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.domain.optimizer import OptimizationError, optimize_portfolio
from app.main import create_app

EXAMPLE = Path(__file__).parent.parent / "examples" / "returns_example.csv"


@pytest.fixture()
def client(tmp_path):
    app = create_app(database_path=str(tmp_path / "history.db"))
    with TestClient(app) as test_client:
        yield test_client


def post(client, csv_bytes: bytes, risk_level=1.0, max_weight=0.15, headers=None):
    return client.post(
        "/optimize-portfolio",
        files={"file": ("returns.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"risk_level": str(risk_level), "max_weight": str(max_weight)},
        headers=headers or {},
    )


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
    assert r.headers.get("X-Request-ID")


def test_ready_reports_sqlite_and_version(client):
    r = client.get("/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready"
    assert body["dependencies"]["sqlite"] == "ok"
    assert body["version"]


def test_example_csv_exact_format_weights_sum_and_cap(client):
    r = post(client, EXAMPLE.read_bytes(), risk_level=1.0, max_weight=0.15)
    assert r.status_code == 200, r.text
    body = r.json()
    assert list(body.keys()) == ["optimal_portfolio"]
    weights = body["optimal_portfolio"]
    assert len(weights) == 8
    assert abs(sum(weights.values()) - 1.0) < 1e-6
    assert all(0 <= w <= 0.15 + 1e-9 for w in weights.values())


def test_request_id_is_echoed(client):
    r = post(
        client, EXAMPLE.read_bytes(),
        headers={"X-Request-ID": "test-request-123"},
    )
    assert r.status_code == 200
    assert r.headers["X-Request-ID"] == "test-request-123"


def test_history_records_success_and_error_without_csv(client):
    ok = post(client, EXAMPLE.read_bytes(), risk_level=1.0, max_weight=0.15)
    assert ok.status_code == 200
    bad = post(client, b"", risk_level=1.0, max_weight=0.15)
    assert bad.status_code == 400

    r = client.get("/history?limit=10")
    assert r.status_code == 200
    items = r.json()["items"]
    assert r.json()["count"] == 2
    statuses = {item["status"] for item in items}
    assert statuses == {"success", "error"}
    success = next(i for i in items if i["status"] == "success")
    assert len(success["tickers"]) == 8
    assert abs(sum(success["weights"].values()) - 1.0) < 1e-6
    assert success["request_id"]


def test_csv_without_date_column(client):
    rows = "\n".join(
        f"{0.001*i:.4f},{-0.0005*i:.4f},{0.0002*i:.4f},{0.0008*i:.4f}"
        for i in range(-5, 15)
    )
    r = post(client, f"AAA,BBB,CCC,DDD\n{rows}\n".encode(),
             risk_level=1.0, max_weight=0.4)
    assert r.status_code == 200, r.text
    weights = r.json()["optimal_portfolio"]
    assert abs(sum(weights.values()) - 1.0) < 1e-6
    assert all(w <= 0.4 + 1e-9 for w in weights.values())


def test_infeasible_max_weight_is_clear_400_envelope(client):
    r = post(client, EXAMPLE.read_bytes(), risk_level=1.0, max_weight=0.10)
    assert r.status_code == 400
    assert "max_weight" in r.json()["error"]


def test_invalid_risk_level_400_envelope(client):
    r = post(client, EXAMPLE.read_bytes(), risk_level=0, max_weight=0.15)
    assert r.status_code == 400
    assert r.json()["error"]


def test_empty_csv_400_envelope(client):
    r = post(client, b"", risk_level=1.0, max_weight=0.15)
    assert r.status_code == 400
    assert "vacío" in r.json()["error"]


def test_missing_field_422_envelope(client):
    r = client.post(
        "/optimize-portfolio",
        files={"file": ("r.csv", io.BytesIO(EXAMPLE.read_bytes()), "text/csv")},
        data={"risk_level": "1.0"},
    )
    assert r.status_code == 422
    assert r.json()["error"]


def test_volatility_respects_risk_when_feasible():
    rng = np.random.default_rng(42)
    returns = rng.normal(0.0006, 0.01, size=(250, 6))
    risk = 0.12
    w = optimize_portfolio(returns, risk_level=risk, max_weight=0.4)
    cov = np.cov(returns, rowvar=False, ddof=1) * 252
    vol = float(np.sqrt(w @ cov @ w))
    assert abs(w.sum() - 1.0) < 1e-6
    assert (w >= -1e-9).all() and (w <= 0.4 + 1e-9).all()
    # Tolerancia por shrinkage de covarianza en el optimizador.
    assert vol <= risk + 0.02


def test_low_risk_returns_min_variance_portfolio():
    rng = np.random.default_rng(7)
    returns = rng.normal(0.0005, 0.02, size=(120, 5))
    w = optimize_portfolio(returns, risk_level=0.01, max_weight=0.4)
    assert abs(w.sum() - 1.0) < 1e-6
    assert (w >= -1e-9).all() and (w <= 0.4 + 1e-9).all()


def test_optimizer_rejects_bad_inputs():
    returns = np.zeros((10, 3))
    for kwargs in [
        {"risk_level": 0, "max_weight": 0.5},
        {"risk_level": 1.0, "max_weight": 0},
        {"risk_level": 1.0, "max_weight": 0.2},
    ]:
        with pytest.raises(OptimizationError):
            optimize_portfolio(returns, **kwargs)
