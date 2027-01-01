"""
Benchmark: how much extra driving does each algorithm cause, and how long does it take?

Every algorithm gets exactly the same city, drivers and riders. Results are
judged by real street distance. "Gap" means how much more total driving an
algorithm needed than Optimal (the Hungarian algorithm, which cannot be beaten).

Run:
    python benchmark/run_benchmark.py            # full run (about a minute or two)
    python benchmark/run_benchmark.py --quick    # small and fast

Output:
    benchmark/results.json   summary numbers (the README quotes these)
    benchmark/results.png    chart (needs matplotlib)
"""

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from system.compare import compare_algorithms  # noqa: E402
from utils.config import SimulationConfig  # noqa: E402

ALGORITHMS = ["greedy", "heap", "dijkstra", "optimal"]
NAMES = {"greedy": "Greedy", "heap": "Heap", "dijkstra": "Dijkstra", "optimal": "Optimal"}
DEMANDS = ["uniform", "hotspot"]

# (drivers, riders, number of random cities to average over)
SIZES_FULL = [(10, 8, 40), (25, 20, 40), (50, 40, 30), (100, 80, 20), (200, 150, 10)]
SIZES_QUICK = [(10, 8, 6), (25, 20, 6), (50, 40, 4)]


def run(sizes):
    rows = []
    for drivers, riders, cities in sizes:
        for demand in DEMANDS:
            gaps = {a: [] for a in ALGORITHMS}
            times = {a: [] for a in ALGORITHMS}
            totals = {a: [] for a in ALGORITHMS}
            for seed in range(1, cities + 1):
                cfg = SimulationConfig(
                    num_drivers=drivers, num_passengers=riders, seed=seed, demand=demand
                )
                out = compare_algorithms(cfg, include_scenario=False)
                for a in ALGORITHMS:
                    m = out["results"][a]["metrics"]
                    gaps[a].append(m["optimality_gap_pct"] or 0.0)
                    times[a].append(m["execution_time_ms"])
                    totals[a].append(m["total_pickup_km"])
            for a in ALGORITHMS:
                rows.append(
                    {
                        "drivers": drivers,
                        "riders": riders,
                        "demand": demand,
                        "cities": cities,
                        "algorithm": a,
                        "mean_extra_driving_pct": round(statistics.mean(gaps[a]), 2),
                        "worst_extra_driving_pct": round(max(gaps[a]), 2),
                        "mean_total_km": round(statistics.mean(totals[a]), 2),
                        "median_time_ms": round(statistics.median(times[a]), 3),
                    }
                )
            print(f"  done: {drivers} drivers / {riders} riders, {demand:<8} ({cities} cities)", flush=True)
    return rows


def print_table(rows):
    print(f"\n{'Size':<14}{'Demand':<10}{'Algorithm':<10}{'Mean extra':>12}{'Worst':>9}{'Median ms':>12}")
    print("-" * 67)
    for r in rows:
        print(
            f"{r['drivers']:>4}/{r['riders']:<8}{r['demand']:<10}{NAMES[r['algorithm']]:<10}"
            f"{r['mean_extra_driving_pct']:>11.1f}%{r['worst_extra_driving_pct']:>8.1f}%{r['median_time_ms']:>12.2f}"
        )


def draw_chart(rows, path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {"greedy": "#ff9f0a", "heap": "#c18bff", "dijkstra": "#64d2ff", "optimal": "#32d74b"}
    bg, fg, grid = "#0d1130", "#eef1ff", "#ffffff22"
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2), facecolor=bg)
    for ax in (ax1, ax2):
        ax.set_facecolor(bg)
        ax.tick_params(colors=fg, labelsize=9)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.grid(axis="y", color=grid, linewidth=0.8)
        ax.set_axisbelow(True)

    # left: average extra driving, across all sizes, for each demand pattern
    width = 0.34
    algos = ["greedy", "heap", "dijkstra"]
    for i, demand in enumerate(DEMANDS):
        vals = [
            statistics.mean(r["mean_extra_driving_pct"] for r in rows if r["algorithm"] == a and r["demand"] == demand)
            for a in algos
        ]
        xs = [j + (i - 0.5) * width for j in range(len(algos))]
        bars = ax1.bar(xs, vals, width * 0.92, color=[colors[a] for a in algos], alpha=1 if demand == "uniform" else 0.55)
        for x, v in zip(xs, vals):
            ax1.text(x, v + 0.4, f"{v:.1f}%", ha="center", color=fg, fontsize=9)
    ax1.set_xticks(range(len(algos)))
    ax1.set_xticklabels([NAMES[a] for a in algos], color=fg)
    ax1.set_title("Extra driving compared with Optimal", color=fg, loc="left", fontsize=12, fontweight="bold")
    ax1.set_ylabel("% more total distance (lower is better)", color=fg, fontsize=9)
    ax1.text(0.99, 0.97, "solid: spread out   faded: rush hour", transform=ax1.transAxes, ha="right", va="top", color=fg, fontsize=8.5)

    # right: median decision time by size (uniform demand)
    sizes = sorted({(r["drivers"], r["riders"]) for r in rows})
    xs = [d for d, _ in sizes]
    for a in ALGORITHMS:
        ys = [next(r["median_time_ms"] for r in rows if r["algorithm"] == a and r["demand"] == "uniform" and (r["drivers"], r["riders"]) == s) for s in sizes]
        ax2.plot(xs, ys, color=colors[a], linewidth=2.4, marker="o", markersize=5)
        ax2.text(xs[-1] * 1.04, ys[-1], NAMES[a], color=colors[a], va="center", fontsize=9, fontweight="bold")
    ax2.set_xscale("log")
    ax2.set_yscale("log")
    ax2.set_xticks(xs)
    ax2.set_xticklabels([str(x) for x in xs])
    ax2.minorticks_off()
    ax2.set_xlim(xs[0] * 0.9, xs[-1] * 1.55)
    ax2.set_title("Time to decide (Python)", color=fg, loc="left", fontsize=12, fontweight="bold")
    ax2.set_xlabel("drivers (riders about 75% of that)", color=fg, fontsize=9)
    ax2.set_ylabel("milliseconds, median (log scale)", color=fg, fontsize=9)

    fig.tight_layout()
    fig.savefig(path, dpi=160, facecolor=bg)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="small, fast run (results are not saved)")
    args = parser.parse_args()

    start = time.time()
    rows = run(SIZES_QUICK if args.quick else SIZES_FULL)
    print_table(rows)
    print(f"\nFinished in {time.time() - start:.0f} s")

    if not args.quick:
        out = Path(__file__).parent
        (out / "results.json").write_text(json.dumps(rows, indent=2) + "\n")
        try:
            draw_chart(rows, out / "results.png")
            print("Saved benchmark/results.json and benchmark/results.png")
        except ImportError:
            print("Saved benchmark/results.json (install matplotlib for the chart)")


if __name__ == "__main__":
    main()
