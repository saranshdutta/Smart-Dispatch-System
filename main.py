"""
Smart Ride Matching and Dispatch System — CLI Entry Point

Usage:
    python main.py --algorithm greedy --drivers 20 --passengers 15
    python main.py --algorithm heap --drivers 50 --passengers 40
    python main.py --algorithm dijkstra --drivers 10 --passengers 8
    python main.py --algorithm optimal --drivers 30 --passengers 25
    python main.py --benchmark --demand hotspot
"""

import argparse
import json
import sys

from system.simulator import Simulator
from system.dispatcher import Dispatcher
from utils.config import SimulationConfig


def print_separator(char: str = "─", width: int = 70):
    print(char * width)


def print_metrics(metrics: dict):
    print_separator()
    print(f"  Algorithm       : {metrics['algorithm']}")
    print(f"  Execution Time  : {metrics['execution_time_ms']:.3f} ms")
    print(f"  Total Matches   : {metrics['total_matches']} / {metrics['total_passengers']}")
    print(f"  Match Rate      : {metrics['match_rate_pct']}%")
    print(f"  Avg Distance    : {metrics['average_distance']:.4f} km")
    print(f"  Min Distance    : {metrics['min_distance']:.4f} km")
    print(f"  Max Distance    : {metrics['max_distance']:.4f} km")
    print_separator()


def run_simulation(args):
    config = SimulationConfig(
        num_drivers=args.drivers,
        num_passengers=args.passengers,
        algorithm=args.algorithm,
        seed=args.seed,
        demand=args.demand,
    )

    print(f"\n🚗  Smart Dispatch System — Running '{args.algorithm}' algorithm")
    print_separator("═")

    simulator = Simulator(config)
    result = simulator.run()

    print(f"\n📍 Drivers     : {args.drivers}")
    print(f"📍 Passengers  : {args.passengers}")

    print("\n📋 TRIP MATCHES:")
    for trip in result["trips"]:
        print(
            f"  ✅  Driver {trip['driver_id']} ➜ Passenger {trip['passenger_id']}  "
            f"| Pickup: {trip['pickup_distance']:.3f} km"
        )

    print("\n📊 PERFORMANCE METRICS:")
    print_metrics(result["metrics"])

    if args.json:
        print("\n🗄  JSON Output:")
        print(json.dumps(result, indent=2))


def run_benchmark(args):
    from system.compare import compare_algorithms

    print("\n🏁  Smart Dispatch System — Algorithm Benchmark")
    print_separator("═")
    print(
        f"   Drivers: {args.drivers} | Passengers: {args.passengers} | "
        f"Seed: {args.seed} | Demand: {args.demand}\n"
    )

    config = SimulationConfig(
        num_drivers=args.drivers,
        num_passengers=args.passengers,
        seed=args.seed,
        demand=args.demand,
    )
    out = compare_algorithms(config, include_scenario=False)

    header = (
        f"{'Algorithm':<26} {'Total km':>9} {'Avg ETA':>8} {'p95 km':>7} "
        f"{'Gap':>7} {'Time (ms)':>10}"
    )
    print(header)
    print_separator()
    for key in out["ranking"]:
        m = out["results"][key]["metrics"]
        gap = m["optimality_gap_pct"]
        print(
            f"{m['algorithm']:<26} "
            f"{m['total_pickup_km']:>9.2f} "
            f"{m['average_eta_min']:>6.2f}m "
            f"{m['p95_pickup_km']:>7.2f} "
            f"{('+' + format(gap, '.1f') + '%') if gap is not None else 'n/a':>7} "
            f"{m['execution_time_ms']:>10.2f}"
        )
    print_separator()
    print("\n✅  Benchmark complete.\n")


def main():
    parser = argparse.ArgumentParser(
        description="Smart Ride Matching and Dispatch System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--algorithm", choices=["greedy", "heap", "dijkstra", "optimal"], default="greedy"
    )
    parser.add_argument("--drivers", type=int, default=20)
    parser.add_argument("--passengers", type=int, default=15)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--demand", choices=["uniform", "hotspot"], default="uniform",
        help="Where passengers appear: spread out, or bunched in busy areas",
    )
    parser.add_argument("--benchmark", action="store_true", help="Compare all algorithms")
    parser.add_argument("--json", action="store_true", help="Output raw JSON result")

    args = parser.parse_args()

    if args.benchmark:
        run_benchmark(args)
    else:
        run_simulation(args)


if __name__ == "__main__":
    main()
