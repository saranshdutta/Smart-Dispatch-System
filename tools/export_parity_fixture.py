"""
Write tests/fixtures/parity.json: a handful of cities, fleets and requests,
plus the matches the *Python* engine makes on them.

The JavaScript engine (frontend/engine.js) loads the same cities and must make
the same matches. That is how we know the browser demo and the Python engine
agree. Run this again after changing any matching code:

    python tools/export_parity_fixture.py

tests/test_parity_fixture.py fails if the committed file is out of date.
"""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from system.dispatcher import ALGORITHM_REGISTRY, Dispatcher  # noqa: E402
from system.simulator import Simulator  # noqa: E402
from utils.config import SimulationConfig  # noqa: E402

FIXTURE_PATH = ROOT / "tests" / "fixtures" / "parity.json"

# name, seed, drivers, passengers, demand
CASES = [
    ("small-uniform", 1, 8, 6, "uniform"),
    ("balanced-uniform", 7, 30, 30, "uniform"),
    ("more-drivers-hotspot", 7, 40, 30, "hotspot"),
    ("more-passengers-uniform", 3, 12, 20, "uniform"),
    ("rush-hour", 21, 50, 45, "hotspot"),
    ("tiny", 5, 3, 2, "uniform"),
]


def build_case(name: str, seed: int, drivers: int, passengers: int, demand: str) -> dict:
    config = SimulationConfig(
        num_drivers=drivers, num_passengers=passengers, seed=seed, demand=demand
    )
    sim = Simulator(config)
    fleet, requests = sim.build_scenario()
    network = sim.network

    expected = {}
    for key in ALGORITHM_REGISTRY:
        dispatcher = Dispatcher(key, network=network)
        trips = dispatcher.dispatch(copy.deepcopy(fleet), copy.deepcopy(requests))
        by_id_d = {d.id: d for d in fleet}
        by_id_p = {p.id: p for p in requests}
        pairs = sorted((t.passenger_id, t.driver_id) for t in trips)
        total = sum(
            network.cost_micro_km(
                (by_id_d[did].latitude, by_id_d[did].longitude),
                (by_id_p[pid].pickup_lat, by_id_p[pid].pickup_lon),
            )
            for pid, did in pairs
        )
        expected[key] = {"pairs": [list(p) for p in pairs], "totalMicro": total}

    return {
        "name": name,
        "seed": seed,
        "demand": demand,
        "network": network.to_dict(),
        "drivers": [
            {"id": d.id, "lat": d.latitude, "lon": d.longitude} for d in fleet
        ],
        "passengers": [
            {
                "id": p.id,
                "lat": p.pickup_lat,
                "lon": p.pickup_lon,
                "dropLat": p.dropoff_lat,
                "dropLon": p.dropoff_lon,
            }
            for p in requests
        ],
        "expected": expected,
    }


def build_fixture() -> dict:
    return {"version": 1, "cases": [build_case(*c) for c in CASES]}


def main() -> None:
    FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE_PATH.write_text(json.dumps(build_fixture(), separators=(",", ":")) + "\n")
    print(f"Wrote {FIXTURE_PATH.relative_to(ROOT)} ({FIXTURE_PATH.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
