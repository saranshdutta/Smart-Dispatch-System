import itertools
import random

import pytest

from algorithms.greedy import GreedyMatcher
from algorithms.heap_match import HeapMatcher
from algorithms.dijkstra import DijkstraMatcher
from algorithms.optimal import OptimalMatcher, hungarian
from models.driver import Driver
from models.passenger import Passenger
from system.compare import compare_algorithms
from utils.config import SimulationConfig
from utils.metrics import MetricsCollector
from utils.road_network import RoadNetwork


def brute_force_best(cost):
    n, m = len(cost), len(cost[0])
    return min(
        sum(cost[i][perm[i]] for i in range(n))
        for perm in itertools.permutations(range(m), n)
    )


class TestHungarian:
    def test_empty_table(self):
        assert hungarian([]) == []

    def test_single_cell(self):
        assert hungarian([[7]]) == [0]

    def test_known_example(self):
        cost = [[4, 1, 3], [2, 0, 5], [3, 2, 2]]
        picked = hungarian(cost)
        assert sum(cost[i][picked[i]] for i in range(3)) == 5

    def test_rejects_more_rows_than_columns(self):
        with pytest.raises(ValueError):
            hungarian([[1], [2]])

    def test_matches_brute_force_on_random_tables(self):
        rng = random.Random(123)
        for _ in range(300):
            n = rng.randint(1, 5)
            m = rng.randint(n, 6)
            cost = [[rng.randint(0, 25) for _ in range(m)] for _ in range(n)]
            picked = hungarian(cost)
            assert len(set(picked)) == n  # nobody shares a column
            assert sum(cost[i][picked[i]] for i in range(n)) == brute_force_best(cost)

    def test_beats_greedy_on_the_classic_trap(self):
        # Greedy grabs the 1 in row 0, forcing row 1 to take 100.
        cost = [[1, 2], [1, 100]]
        picked = hungarian(cost)
        assert sum(cost[i][picked[i]] for i in range(2)) == 3


def scenario(seed, drivers=25, passengers=20, demand="uniform"):
    from system.simulator import Simulator

    sim = Simulator(SimulationConfig(num_drivers=drivers, num_passengers=passengers,
                                     seed=seed, demand=demand))
    fleet, requests = sim.build_scenario()
    return sim.network, fleet, requests


def total_road_km(net, trips, fleet, requests):
    d = {x.id: x for x in fleet}
    p = {x.id: x for x in requests}
    return sum(
        net.cost_micro_km((d[t.driver_id].latitude, d[t.driver_id].longitude),
                          (p[t.passenger_id].pickup_lat, p[t.passenger_id].pickup_lon))
        for t in trips
    ) / 1_000_000


class TestOptimalMatcher:
    @pytest.mark.parametrize("seed", range(12))
    @pytest.mark.parametrize("demand", ["uniform", "hotspot"])
    def test_optimal_never_loses_on_total_road_distance(self, seed, demand):
        net, fleet, requests = scenario(seed, demand=demand)
        totals = {}
        for cls in (GreedyMatcher, HeapMatcher, DijkstraMatcher, OptimalMatcher):
            import copy
            f, r = copy.deepcopy(fleet), copy.deepcopy(requests)
            trips = cls().match(f, r, MetricsCollector(), net)
            assert len(trips) == len(requests)
            totals[cls.__name__] = total_road_km(net, trips, fleet, requests)
        best = min(totals.values())
        assert totals["OptimalMatcher"] == pytest.approx(best)

    def test_more_passengers_than_drivers(self):
        net, fleet, requests = scenario(3, drivers=8, passengers=14)
        trips = OptimalMatcher().match(fleet, requests, MetricsCollector(), net)
        assert len(trips) == 8
        assert len({t.driver_id for t in trips}) == 8
        assert len({t.passenger_id for t in trips}) == 8

    def test_more_drivers_than_passengers(self):
        net, fleet, requests = scenario(4, drivers=30, passengers=6)
        trips = OptimalMatcher().match(fleet, requests, MetricsCollector(), net)
        assert len(trips) == 6

    def test_matches_brute_force_on_a_small_city(self):
        net, fleet, requests = scenario(5, drivers=6, passengers=5)
        table = net.cost_matrix(
            [(p.pickup_lat, p.pickup_lon) for p in requests],
            [(d.latitude, d.longitude) for d in fleet],
        )
        trips = OptimalMatcher().match(fleet, requests, MetricsCollector(), net)
        got = sum(t.pickup_distance for t in trips) * 1_000_000
        assert round(got) == brute_force_best(table)


class TestHeapClosestPairFirst:
    def test_commits_the_globally_closest_pair_first(self):
        net, fleet, requests = scenario(11)
        from utils.distance import haversine_micro_km
        best = min(
            (haversine_micro_km(p.pickup_lat, p.pickup_lon, d.latitude, d.longitude), pi, di)
            for pi, p in enumerate(requests) for di, d in enumerate(fleet)
        )
        trips = HeapMatcher().match(fleet, requests, MetricsCollector(), net)
        assert (fleet[best[2]].id, requests[best[1]].id) in {(t.driver_id, t.passenger_id) for t in trips}

    def test_is_not_just_greedy_in_disguise(self):
        import copy
        differs = 0
        for seed in range(15):
            net, fleet, requests = scenario(seed, demand="hotspot")
            g = GreedyMatcher().match(copy.deepcopy(fleet), copy.deepcopy(requests), MetricsCollector(), net)
            h = HeapMatcher().match(copy.deepcopy(fleet), copy.deepcopy(requests), MetricsCollector(), net)
            if {(t.driver_id, t.passenger_id) for t in g} != {(t.driver_id, t.passenger_id) for t in h}:
                differs += 1
        assert differs > 0


class TestCompare:
    def test_every_algorithm_serves_the_same_number(self):
        out = compare_algorithms(SimulationConfig(num_drivers=30, num_passengers=20, seed=1),
                                 include_scenario=False)
        served = {r["metrics"]["total_matches"] for r in out["results"].values()}
        assert served == {20}

    def test_optimal_is_best_with_zero_gap(self):
        out = compare_algorithms(SimulationConfig(num_drivers=30, num_passengers=20, seed=2),
                                 include_scenario=False)
        assert out["best"] == "optimal"
        assert out["results"]["optimal"]["metrics"]["optimality_gap_pct"] == 0.0
        for r in out["results"].values():
            assert r["metrics"]["optimality_gap_pct"] >= 0

    def test_same_seed_gives_same_answer(self):
        cfg = SimulationConfig(num_drivers=20, num_passengers=15, seed=9)
        a = compare_algorithms(cfg, include_scenario=False)
        b = compare_algorithms(cfg, include_scenario=False)
        for key in a["results"]:
            ma, mb = a["results"][key]["metrics"], b["results"][key]["metrics"]
            assert ma["total_pickup_km"] == mb["total_pickup_km"]
            assert [t["driver_id"] for t in a["results"][key]["trips"]] == \
                   [t["driver_id"] for t in b["results"][key]["trips"]]

    def test_scenario_is_included_on_request(self):
        out = compare_algorithms(SimulationConfig(num_drivers=5, num_passengers=4), include_scenario=True)
        sc = out["scenario"]
        assert len(sc["drivers"]) == 5 and len(sc["passengers"]) == 4
        assert sc["network"]["rows"] == 18 and sc["network"]["edges"]

    def test_trips_carry_a_street_route(self):
        out = compare_algorithms(SimulationConfig(num_drivers=5, num_passengers=4), include_scenario=False)
        for r in out["results"].values():
            for t in r["trips"]:
                assert len(t["pickup_path"]) >= 2

    def test_unmatched_passengers_are_reported(self):
        out = compare_algorithms(SimulationConfig(num_drivers=3, num_passengers=7), include_scenario=False)
        for r in out["results"].values():
            assert len(r["unmatched_passengers"]) == 4
