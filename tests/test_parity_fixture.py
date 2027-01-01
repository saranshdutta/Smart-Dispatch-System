"""The committed parity fixture must match what the Python engine produces today."""

import json

from tools.export_parity_fixture import FIXTURE_PATH, build_fixture


def test_parity_fixture_is_up_to_date():
    committed = json.loads(FIXTURE_PATH.read_text())
    fresh = json.loads(json.dumps(build_fixture()))
    assert committed == fresh, (
        "tests/fixtures/parity.json is stale. "
        "Run: python tools/export_parity_fixture.py"
    )


def test_fixture_covers_every_algorithm_and_shape():
    fixture = json.loads(FIXTURE_PATH.read_text())
    shapes = set()
    for case in fixture["cases"]:
        assert set(case["expected"]) == {"greedy", "heap", "dijkstra", "optimal"}
        p, d = len(case["passengers"]), len(case["drivers"])
        shapes.add("more_passengers" if p > d else "more_drivers" if d > p else "equal")
    assert shapes == {"more_passengers", "more_drivers", "equal"}
