from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_health():
    assert client.get("/health").json()["status"] == "ok"


def test_lists_four_algorithms():
    algos = client.get("/api/algorithms").json()["algorithms"]
    assert {a["key"] for a in algos} == {"greedy", "heap", "dijkstra", "optimal"}


def test_simulate_returns_trips_and_metrics():
    res = client.post("/api/simulate", json={"num_drivers": 10, "num_passengers": 6, "algorithm": "optimal"})
    assert res.status_code == 200
    body = res.json()
    assert len(body["trips"]) == 6
    assert body["metrics"]["total_pickup_km"] > 0


def test_simulate_rejects_unknown_algorithm():
    res = client.post("/api/simulate", json={"algorithm": "teleport"})
    assert res.status_code == 422


def test_compare_ranks_optimal_first():
    res = client.post("/api/compare", json={"num_drivers": 25, "num_passengers": 18, "seed": 3})
    assert res.status_code == 200
    body = res.json()
    assert body["best"] == "optimal"
    assert set(body["results"]) == {"greedy", "heap", "dijkstra", "optimal"}
    assert "network" in body["scenario"]


def test_compare_can_skip_the_scenario():
    res = client.post("/api/compare", json={"num_drivers": 5, "num_passengers": 4, "include_scenario": False})
    assert "scenario" not in res.json()


def test_compare_rejects_bad_demand():
    res = client.post("/api/compare", json={"demand": "chaos"})
    assert res.status_code == 422


def test_benchmark_endpoint():
    res = client.post("/api/benchmark?num_drivers=20&num_passengers=10")
    assert res.status_code == 200
    assert len(res.json()["benchmark"]) == 4


def test_dashboard_is_served_from_the_root():
    page = client.get("/")
    assert page.status_code == 200
    assert "Dispatch Lab" in page.text
    # the page loads these by relative path, so they must resolve from "/"
    for asset in ("style.css", "app.js", "engine.js"):
        assert client.get(f"/{asset}").status_code == 200


def test_static_mount_does_not_hide_the_api():
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/api/algorithms").status_code == 200
