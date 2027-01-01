"""
Run every matching algorithm on the *same* city, fleet and requests, then rank
them. This is the heart of Dispatch Lab: a fair fight.
"""

import copy
from typing import Dict, List, Optional

from system.dispatcher import ALGORITHM_REGISTRY, Dispatcher
from system.simulator import Simulator
from utils.config import SimulationConfig


def compare_algorithms(
    config: Optional[SimulationConfig] = None,
    algorithms: Optional[List[str]] = None,
    include_scenario: bool = True,
) -> Dict:
    """
    Returns:
        {
          "scenario": {network, drivers, passengers, config},   (optional)
          "results":  {algo_key: {info, metrics, trips}},
          "ranking":  [algo_key, ...]  best total pickup distance first,
          "best":     algo_key,
        }

    Every result carries `optimality_gap_pct`: how much more total pickup
    distance that algorithm used compared with the best one (0 = as good as
    the best).
    """
    config = config or SimulationConfig()
    keys = algorithms or list(ALGORITHM_REGISTRY.keys())

    sim = Simulator(config)
    drivers, passengers = sim.build_scenario()
    network = sim.network

    results: Dict[str, dict] = {}
    for key in keys:
        fleet = copy.deepcopy(drivers)          # each algorithm gets a fresh copy
        requests = copy.deepcopy(passengers)
        if network is not None:
            network.clear_cache()               # fair timing: nobody reuses another's routes
        dispatcher = Dispatcher(key, network=network)
        trips = dispatcher.dispatch(fleet, requests)
        metrics = dispatcher.metrics.to_dict()
        matched_ids = {t.passenger_id for t in trips}
        results[key] = {
            "info": dispatcher.algorithm_info(),
            "metrics": metrics,
            "trips": [t.to_dict() for t in trips],
            "unmatched_passengers": [p.id for p in requests if p.id not in matched_ids],
        }

    # Fair ranking: only compare algorithms that served the most passengers.
    most_served = max(r["metrics"]["total_matches"] for r in results.values())
    comparable = [k for k, r in results.items() if r["metrics"]["total_matches"] == most_served]
    best_total = min(results[k]["metrics"]["total_pickup_km"] for k in comparable)
    for key, r in results.items():
        total = r["metrics"]["total_pickup_km"]
        if key in comparable and best_total > 0:
            r["metrics"]["optimality_gap_pct"] = round((total / best_total - 1) * 100, 2)
        else:
            r["metrics"]["optimality_gap_pct"] = 0.0 if key in comparable else None

    ranking = sorted(
        keys,
        key=lambda k: (
            -results[k]["metrics"]["total_matches"],
            results[k]["metrics"]["total_pickup_km"],
            results[k]["metrics"]["execution_time_ms"],
        ),
    )

    out: Dict = {"results": results, "ranking": ranking, "best": ranking[0]}
    if include_scenario:
        out["scenario"] = {
            "config": config.to_dict(),
            "network": network.to_dict() if network else None,
            "drivers": [d.to_dict() for d in drivers],
            "passengers": [p.to_dict() for p in passengers],
        }
    return out
