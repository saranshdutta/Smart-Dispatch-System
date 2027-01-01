# Dispatch Lab

[![Tests](https://github.com/saranshdutta/Smart-Dispatch-System/actions/workflows/tests.yml/badge.svg)](https://github.com/saranshdutta/Smart-Dispatch-System/actions/workflows/tests.yml)

**Four ride-matching algorithms race on the same city. The one that drives least wins.**

Greedy, Heap, Dijkstra and Optimal (the Hungarian algorithm) get the same streets, the same drivers and the same riders. Every result is judged by the real street distance a driver would drive. It runs entirely in your browser, and the matching engine is also written in Python with a REST API.

*(Earlier name: Smart Ride Matching & Dispatch System.)*

![The four algorithms racing on one city](docs/screenshots/race.gif)

<details>
<summary>More screenshots</summary>

![Dashboard after a race](docs/screenshots/dispatch-lab.png)
![Scoreboard](docs/screenshots/scoreboard.png)

</details>

## What I found

I ran every algorithm on 280 random cities (five sizes from 10 to 200 drivers, spread-out and rush-hour demand). Each number is the average extra driving compared with Optimal, which cannot be beaten on total distance.

| Algorithm | Spread-out city | Rush hour | Picks by | Rider order |
|---|---|---|---|---|
| Optimal (Hungarian) | 0% | 0% | street distance, all at once | best overall |
| Heap | 12.0% more | 6.3% more | straight line | closest pair first |
| Dijkstra | 18.6% more | 9.2% more | street distance | first come, first served |
| Greedy | 22.7% more | 12.3% more | straight line | first come, first served |

![Benchmark chart](benchmark/results.png)

Three things stood out:

1. **The order you decide in matters more than how you measure distance.** Heap uses straight lines but always locks in the closest pair first. It beat Dijkstra, which uses real streets but serves riders in arrival order, in 9 of 10 settings.
2. **Optimal is not free.** In Python it took about 7 to 20 times longer than Greedy, but still only around 0.1 to 0.3 seconds at 200 drivers.
3. **An earlier version of this project claimed "Heap is faster than Greedy".** That was wrong. The old Heap always gave exactly the same answer as Greedy. I rewrote it so it really does something different, and fixed the complexity claims.

Reproduce everything: `python benchmark/run_benchmark.py` (about 20 seconds). Numbers are in `benchmark/results.json`. Timings depend on your machine.

## Try it

```bash
git clone https://github.com/saranshdutta/Smart-Dispatch-System.git
cd Smart-Dispatch-System
python -m http.server 8080 --directory frontend
# open http://localhost:8080
```

There is nothing to install. The page has:

- a live race of all four algorithms, with four situations (spread out, rush hour, stadium exit, airport queue), sliders for drivers and riders, and a city number that builds a different random city
- a scoreboard you can sort by total driving, average wait, longest wait or decision time
- a speed test that times each algorithm on your own device, from 10 to 400 riders
- shareable links: the address bar keeps the settings, so a link reproduces the exact race

## How it works, in plain words

**The city.** An 18 by 18 grid of intersections. Some streets are closed at random (up to 12% of them), but the city always stays connected. A straight line across a closed stretch often lies about the real drive.

**The four algorithms.**

| | Idea | Time |
|---|---|---|
| **Greedy** | Riders in arrival order. Each takes the closest free driver by straight line. | O(P·D) |
| **Heap** | Put every rider and driver pair in a min-heap. Lock in the closest free pair, repeat. | O(P·D·log(P·D)) |
| **Dijkstra** | Like Greedy, but "closest" means the shortest drive along open streets, found with Dijkstra's algorithm. | O(P·((V+E) log V + D)) |
| **Optimal** | Hungarian algorithm: look at the whole table of street distances at once and find the assignment with the smallest total. | O(n²·m) |

P is riders, D is drivers, V is intersections and E is streets.

**Keeping it fair.** All algorithms run on one city. Afterwards every match is measured the same way, by its real street route, so an algorithm is never graded by its own ruler. Distances are kept as whole numbers (micro-kilometres), so ties break the same way every time and results are exactly repeatable.

## Two engines that agree

The matching logic exists twice: in Python (`algorithms/`, `utils/road_network.py`) and in JavaScript (`frontend/engine.js`), which powers the browser demo. A test keeps them honest:

- `tools/export_parity_fixture.py` builds six test cities with the Python engine and records every match it makes (`tests/fixtures/parity.json`)
- `frontend/engine.test.mjs` loads the same cities into the JavaScript engine and checks it makes **identical matches**. For Optimal, where several plans can tie, it checks the total.
- `tests/test_parity_fixture.py` fails if the saved file is out of date, so the two can't drift apart

## Tests

```bash
pip install -r requirements.txt
pytest          # 125 Python tests
npm test        # 37 browser-engine tests (Node 20+, nothing to install)
```

Some of what is checked: the Hungarian algorithm against brute force on hundreds of random tables, Optimal never losing across many seeds and demand patterns, cities always staying connected, and the API's validation and routes. GitHub Actions runs both suites on every push.

## API

```bash
pip install -r requirements.txt
uvicorn api.main:app --reload --port 8000
```

The dashboard is served at `http://127.0.0.1:8000/` and interactive API docs at `/docs`.

| Method | Endpoint | What it does |
|---|---|---|
| `POST` | `/api/compare` | Race all four algorithms on one city and rank them |
| `POST` | `/api/simulate` | Run one algorithm |
| `POST` | `/api/benchmark` | Quick comparison with default settings |
| `GET` | `/api/algorithms` | Algorithms with their complexity |
| `GET` | `/api/drivers`, `/api/passengers`, `/api/trips`, `/api/metrics` | Data from the last simulation |
| `GET` | `/health` | Health check |

```bash
curl -X POST localhost:8000/api/compare \
  -H "Content-Type: application/json" \
  -d '{"num_drivers": 40, "num_passengers": 30, "seed": 7, "demand": "hotspot"}'
```

Each result includes `optimality_gap_pct`, the extra driving compared with the best algorithm.

### Command line

```bash
python main.py --benchmark --drivers 40 --passengers 30 --seed 7
```

```
Algorithm                   Total km  Avg ETA  p95 km     Gap  Time (ms)
Optimal (Hungarian)            42.70   2.85m    2.76   +0.0%       7.08
Dijkstra Road Routing          45.45   3.03m    2.69   +6.5%       6.12
Heap Closest-Pair              47.31   3.15m    3.96  +10.8%       3.11
Greedy Nearest Driver          48.21   3.21m    2.69  +12.9%       0.80
```

(One city, one run. The benchmark above averages many cities.)

## Project layout

```
algorithms/     greedy, heap_match, dijkstra, optimal (Hungarian) + a shared base class
models/         Driver, Passenger, Trip
system/         dispatcher (Strategy pattern), simulator (city + demand), compare (fair race)
utils/          road network, distance maths, metrics, config
api/            FastAPI app and routes; also serves the dashboard
frontend/       the dashboard: engine.js (JS port), app.js, style.css, engine tests
benchmark/      run_benchmark.py, results.json, results.png
tests/          pytest suite and the parity fixture
tools/          export_parity_fixture.py
```

The `Dispatcher` takes any algorithm that follows the `MatchingAlgorithm` interface, so adding a fifth one means writing one class and registering it. That is the Strategy pattern and the Open/Closed principle in practice.

## Deploy

- **Just the demo (recommended).** It is static files. Deploy the `frontend` folder to Vercel, Netlify or GitHub Pages. On Vercel, set the Root Directory to `frontend` and the framework to Other.
- **API and demo together.** Use the included `Dockerfile` or `render.yaml` (Render, free plan).

## Limits

- The city is synthetic. It is a grid with random closed streets, not real map data.
- Trips are one-way pickups at a fixed 30 km/h for wait times. There is no traffic, and drivers don't become free again.
- Optimal minimises total driving, not the longest single wait. The scoreboard lets you compare both.

## Tech

Python 3.12, FastAPI, Pydantic, pytest. Browser: plain JavaScript, Canvas, CSS (no frameworks, no dependencies). Font: Bricolage Grotesque (SIL Open Font License, included in `frontend/fonts`).

## License

MIT
