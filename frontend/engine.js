/**
 * Dispatch Lab engine — a JavaScript port of the Python matching engine.
 *
 * The same four algorithms (Greedy, Heap, Dijkstra, Optimal) run here in the
 * browser, so the demo needs no server. tests/fixtures/parity.json is produced
 * by the Python engine; `npm test` checks that this file makes identical
 * matches on it.
 *
 * Distances are whole numbers (metres on the street, micro-km for trip costs),
 * so both engines agree exactly.
 */

export const MICRO = 1_000_000;
export const SPEED_KMH = 30; // assumed average city driving speed
export const ALGORITHMS = [
  { key: 'greedy', name: 'Greedy', long: 'Greedy Nearest Driver', time: 'O(P·D)' },
  { key: 'heap', name: 'Heap', long: 'Heap Closest-Pair', time: 'O(P·D log(P·D))' },
  { key: 'dijkstra', name: 'Dijkstra', long: 'Dijkstra Road Routing', time: 'O(P·((V+E) log V + D))' },
  { key: 'optimal', name: 'Optimal', long: 'Optimal (Hungarian)', time: 'O(n²·m)' },
];

// ── distance ────────────────────────────────────────────────────────────────

export function haversineKm(lat1, lon1, lat2, lon2) {
  const R = 6371.0;
  const rad = (d) => (d * Math.PI) / 180;
  const phi1 = rad(lat1);
  const phi2 = rad(lat2);
  const dPhi = rad(lat2 - lat1);
  const dLam = rad(lon2 - lon1);
  const a = Math.sin(dPhi / 2) ** 2 + Math.cos(phi1) * Math.cos(phi2) * Math.sin(dLam / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export function haversineMicroKm(lat1, lon1, lat2, lon2) {
  return Math.floor(haversineKm(lat1, lon1, lat2, lon2) * MICRO + 0.5);
}

// ── seeded randomness (for generating cities and scenarios) ────────────────

export function makeRng(seed) {
  let a = seed >>> 0;
  const next = () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  return {
    next,
    int: (n) => Math.floor(next() * n),
    range: (lo, hi) => lo + (hi - lo) * next(),
    gauss: (mean = 0, sd = 1) => {
      const u = 1 - next();
      const v = next();
      return mean + sd * Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
    },
  };
}

// ── road network ────────────────────────────────────────────────────────────

export const DEFAULT_BOUNDS = [28.58, 28.68, 77.15, 77.27]; // latMin, latMax, lonMin, lonMax

export class RoadNetwork {
  /** Build a fresh random city. Use RoadNetwork.fromData() to load an existing one. */
  constructor({ rows = 18, cols = 18, bounds = DEFAULT_BOUNDS, seed = 0, closureRate = 0.12 } = {}) {
    this.rows = rows;
    this.cols = cols;
    [this.latMin, this.latMax, this.lonMin, this.lonMax] = bounds;
    this.nodes = [];
    for (let r = 0; r < rows; r++) {
      const lat = this.latMin + ((this.latMax - this.latMin) * r) / (rows - 1);
      for (let c = 0; c < cols; c++) {
        const lon = this.lonMin + ((this.lonMax - this.lonMin) * c) / (cols - 1);
        this.nodes.push([lat, lon]);
      }
    }
    this.edges = [];
    this.adj = this.nodes.map(() => []);
    this._distCache = new Map();
    this._buildStreets(seed, closureRate);
  }

  static fromData({ rows, cols, bounds, nodes, edges }) {
    const net = Object.create(RoadNetwork.prototype);
    net.rows = rows;
    net.cols = cols;
    [net.latMin, net.latMax, net.lonMin, net.lonMax] = bounds;
    net.nodes = nodes;
    net.edges = edges;
    net.adj = nodes.map(() => []);
    for (const [a, b, w] of edges) {
      net.adj[a].push([b, w]);
      net.adj[b].push([a, w]);
    }
    net._distCache = new Map();
    return net;
  }

  nodeId(r, c) {
    return r * this.cols + c;
  }

  _buildStreets(seed, closureRate) {
    const rng = makeRng(seed);
    const candidates = [];
    for (let r = 0; r < this.rows; r++) {
      for (let c = 0; c < this.cols; c++) {
        if (c + 1 < this.cols) candidates.push([this.nodeId(r, c), this.nodeId(r, c + 1)]);
        if (r + 1 < this.rows) candidates.push([this.nodeId(r, c), this.nodeId(r + 1, c)]);
      }
    }
    for (let i = candidates.length - 1; i > 0; i--) {
      const j = rng.int(i + 1);
      [candidates[i], candidates[j]] = [candidates[j], candidates[i]];
    }
    const parent = this.nodes.map((_, i) => i);
    const find = (x) => {
      while (parent[x] !== x) {
        parent[x] = parent[parent[x]];
        x = parent[x];
      }
      return x;
    };
    const kept = [];
    for (const [a, b] of candidates) {
      const ra = find(a);
      const rb = find(b);
      if (ra !== rb) {
        parent[ra] = rb;
        kept.push([a, b]); // needed to keep the city connected
      } else if (rng.next() >= closureRate) {
        kept.push([a, b]);
      }
    }
    kept.sort((x, y) => x[0] - y[0] || x[1] - y[1]);
    for (const [a, b] of kept) {
      const w = Math.max(
        1,
        Math.floor(haversineKm(...this.nodes[a], ...this.nodes[b]) * 1000 + 0.5),
      );
      this.edges.push([a, b, w]);
      this.adj[a].push([b, w]);
      this.adj[b].push([a, w]);
    }
  }

  nearestNode(lat, lon) {
    const dLat = (this.latMax - this.latMin) / (this.rows - 1);
    const dLon = (this.lonMax - this.lonMin) / (this.cols - 1);
    let r = Math.trunc((lat - this.latMin) / dLat + 0.5);
    let c = Math.trunc((lon - this.lonMin) / dLon + 0.5);
    r = Math.min(Math.max(r, 0), this.rows - 1);
    c = Math.min(Math.max(c, 0), this.cols - 1);
    return this.nodeId(r, c);
  }

  /** Street distance in metres from `source` to every intersection (Dijkstra). */
  distancesFrom(source) {
    const cached = this._distCache.get(source);
    if (cached) return cached;
    const dist = new Array(this.nodes.length).fill(Infinity);
    dist[source] = 0;
    const heap = new MinHeap();
    heap.push([0, source]);
    while (heap.size) {
      const [d, u] = heap.pop();
      if (d > dist[u]) continue;
      for (const [v, w] of this.adj[u]) {
        const nd = d + w;
        if (nd < dist[v]) {
          dist[v] = nd;
          heap.push([nd, v]);
        }
      }
    }
    this._distCache.set(source, dist);
    return dist;
  }

  /** Forget cached street distances (so timings start cold). */
  clearCache() {
    this._distCache.clear();
  }

  /** Shortest street route from `source` to `target` as a list of intersections. */
  path(source, target) {
    const dist = new Array(this.nodes.length).fill(Infinity);
    const prev = new Array(this.nodes.length).fill(-1);
    dist[source] = 0;
    const heap = new MinHeap();
    heap.push([0, source]);
    while (heap.size) {
      const [d, u] = heap.pop();
      if (d > dist[u]) continue;
      if (u === target) break;
      for (const [v, w] of this.adj[u]) {
        const nd = d + w;
        if (nd < dist[v]) {
          dist[v] = nd;
          prev[v] = u;
          heap.push([nd, v]);
        }
      }
    }
    const route = [target];
    while (route[route.length - 1] !== source) route.push(prev[route[route.length - 1]]);
    return route.reverse();
  }

  snapMicroKm(lat, lon, node) {
    return haversineMicroKm(lat, lon, this.nodes[node][0], this.nodes[node][1]);
  }

  /** Cost in micro-km of driving from point a to point b on the streets. */
  costMicroKm(a, b) {
    const na = this.nearestNode(a[0], a[1]);
    const nb = this.nearestNode(b[0], b[1]);
    return (
      this.snapMicroKm(a[0], a[1], na) +
      this.distancesFrom(na)[nb] * 1000 +
      this.snapMicroKm(b[0], b[1], nb)
    );
  }

  /** cost[p][d] = road cost from driver d to passenger p. */
  costMatrix(passengerPoints, driverPoints) {
    return passengerPoints.map((p) => driverPoints.map((d) => this.costMicroKm(d, p)));
  }
}

/** Minimal binary min-heap of [priority, ...payload] arrays (compares element 0, then 1, then 2). */
export class MinHeap {
  constructor() {
    this.a = [];
  }
  get size() {
    return this.a.length;
  }
  static less(x, y) {
    for (let i = 0; i < Math.max(x.length, y.length); i++) {
      if (x[i] !== y[i]) return x[i] < y[i];
    }
    return false;
  }
  push(item) {
    const a = this.a;
    a.push(item);
    let i = a.length - 1;
    while (i > 0) {
      const p = (i - 1) >> 1;
      if (!MinHeap.less(a[i], a[p])) break;
      [a[i], a[p]] = [a[p], a[i]];
      i = p;
    }
  }
  pop() {
    const a = this.a;
    const top = a[0];
    const last = a.pop();
    if (a.length) {
      a[0] = last;
      let i = 0;
      for (;;) {
        const l = 2 * i + 1;
        const r = l + 1;
        let m = i;
        if (l < a.length && MinHeap.less(a[l], a[m])) m = l;
        if (r < a.length && MinHeap.less(a[r], a[m])) m = r;
        if (m === i) break;
        [a[i], a[m]] = [a[m], a[i]];
        i = m;
      }
    }
    return top;
  }
}

// ── matching algorithms ─────────────────────────────────────────────────────
// Input:  drivers [{id, lat, lon}], passengers [{id, lat, lon, dropLat, dropLon}]
// Output: [{passengerIdx, driverIdx}] in passenger order

const pickup = (p) => [p.lat, p.lon];
const where = (d) => [d.lat, d.lon];

/** Serve passengers in arrival order; each takes the nearest free driver (straight line). */
export function greedy(drivers, passengers) {
  const free = drivers.map((_, i) => i);
  const pairs = [];
  for (let pi = 0; pi < passengers.length && free.length; pi++) {
    let best = -1;
    let bestCost = Infinity;
    for (let k = 0; k < free.length; k++) {
      const d = drivers[free[k]];
      const cost = haversineMicroKm(passengers[pi].lat, passengers[pi].lon, d.lat, d.lon);
      if (cost < bestCost) {
        bestCost = cost;
        best = k;
      }
    }
    pairs.push({ passengerIdx: pi, driverIdx: free[best] });
    free.splice(best, 1);
  }
  return pairs;
}

/** Commit the globally closest (passenger, driver) pair first, using a min-heap. */
export function heap(drivers, passengers) {
  const h = new MinHeap();
  const all = [];
  passengers.forEach((p, pi) =>
    drivers.forEach((d, di) =>
      all.push([haversineMicroKm(p.lat, p.lon, d.lat, d.lon), pi, di]),
    ),
  );
  // Heapify by pushing: keeps the code short and is fast enough for demo sizes.
  for (const item of all) h.push(item);
  const usedP = new Set();
  const usedD = new Set();
  const wanted = Math.min(passengers.length, drivers.length);
  const pairs = [];
  while (h.size && pairs.length < wanted) {
    const [, pi, di] = h.pop();
    if (usedP.has(pi) || usedD.has(di)) continue;
    usedP.add(pi);
    usedD.add(di);
    pairs.push({ passengerIdx: pi, driverIdx: di });
  }
  return pairs.sort((x, y) => x.passengerIdx - y.passengerIdx);
}

/** Arrival order again, but "nearest" means shortest street route (Dijkstra). */
export function dijkstra(drivers, passengers, network) {
  const used = new Set();
  const pairs = [];
  for (let pi = 0; pi < passengers.length && used.size < drivers.length; pi++) {
    let best = -1;
    let bestCost = Infinity;
    for (let di = 0; di < drivers.length; di++) {
      if (used.has(di)) continue;
      const cost = network.costMicroKm(where(drivers[di]), pickup(passengers[pi]));
      if (cost < bestCost) {
        bestCost = cost;
        best = di;
      }
    }
    used.add(best);
    pairs.push({ passengerIdx: pi, driverIdx: best });
  }
  return pairs;
}

/**
 * Hungarian algorithm: cheapest way to give every row its own column.
 * `cost` is n x m with n <= m, whole numbers only.
 */
export function hungarian(cost) {
  const n = cost.length;
  if (n === 0) return [];
  const m = cost[0].length;
  if (n > m) throw new Error('hungarian() needs at least as many columns as rows');
  const INF = 2 ** 50;
  const u = new Array(n + 1).fill(0);
  const v = new Array(m + 1).fill(0);
  const owner = new Array(m + 1).fill(0);
  const way = new Array(m + 1).fill(0);
  for (let i = 1; i <= n; i++) {
    owner[0] = i;
    let j0 = 0;
    const minSlack = new Array(m + 1).fill(INF);
    const used = new Array(m + 1).fill(false);
    do {
      used[j0] = true;
      const i0 = owner[j0];
      let delta = INF;
      let j1 = 0;
      for (let j = 1; j <= m; j++) {
        if (!used[j]) {
          const cur = cost[i0 - 1][j - 1] - u[i0] - v[j];
          if (cur < minSlack[j]) {
            minSlack[j] = cur;
            way[j] = j0;
          }
          if (minSlack[j] < delta) {
            delta = minSlack[j];
            j1 = j;
          }
        }
      }
      for (let j = 0; j <= m; j++) {
        if (used[j]) {
          u[owner[j]] += delta;
          v[j] -= delta;
        } else {
          minSlack[j] -= delta;
        }
      }
      j0 = j1;
    } while (owner[j0] !== 0);
    do {
      const j1 = way[j0];
      owner[j0] = owner[j1];
      j0 = j1;
    } while (j0 !== 0);
  }
  const result = new Array(n).fill(-1);
  for (let j = 1; j <= m; j++) if (owner[j]) result[owner[j] - 1] = j - 1;
  return result;
}

/** Look at every cost at once and pick the assignment with the smallest total street distance. */
export function optimal(drivers, passengers, network) {
  const table = network.costMatrix(passengers.map(pickup), drivers.map(where)); // [p][d]
  let pairs;
  if (passengers.length <= drivers.length) {
    pairs = hungarian(table).map((di, pi) => ({ passengerIdx: pi, driverIdx: di }));
  } else {
    const flipped = drivers.map((_, di) => passengers.map((_, pi) => table[pi][di]));
    pairs = hungarian(flipped).map((pi, di) => ({ passengerIdx: pi, driverIdx: di }));
  }
  return pairs.sort((x, y) => x.passengerIdx - y.passengerIdx);
}

export const MATCHERS = { greedy, heap, dijkstra, optimal };

// ── scenarios ───────────────────────────────────────────────────────────────

export const PRESETS = {
  uniform: { label: 'Spread out', note: 'Drivers and riders appear anywhere in the city.' },
  hotspot: { label: 'Rush hour', note: 'Riders bunch up around two busy areas.' },
  stadium: { label: 'Stadium', note: 'Almost every rider starts near one spot.' },
  airport: { label: 'Airport', note: 'All drivers wait in one corner. Riders are spread out.' },
};

export function generateScenario({
  drivers = 30,
  passengers = 24,
  seed = 1,
  preset = 'uniform',
  rows = 18,
  cols = 18,
} = {}) {
  const network = new RoadNetwork({ rows, cols, seed });
  const rng = makeRng(seed * 7919 + 13);
  const anyNode = () => network.nodes[rng.int(network.nodes.length)];
  const clamp = (x, hi) => Math.min(Math.max(x, 0), hi);
  const near = (row, col, sd) =>
    network.nodes[
      network.nodeId(
        clamp(Math.round(row + rng.gauss(0, sd)), rows - 1),
        clamp(Math.round(col + rng.gauss(0, sd)), cols - 1),
      )
    ];

  const centres =
    preset === 'hotspot'
      ? [
          [rng.int(rows), rng.int(cols)],
          [rng.int(rows), rng.int(cols)],
        ]
      : preset === 'stadium'
        ? [[rng.int(rows), rng.int(cols)]]
        : null;

  const fleet = [];
  for (let i = 0; i < drivers; i++) {
    const [lat, lon] = preset === 'airport' ? near(rows - 2, 1, 1.4) : anyNode();
    fleet.push({ id: `D${String(i + 1).padStart(3, '0')}`, lat, lon });
  }
  const riders = [];
  for (let i = 0; i < passengers; i++) {
    let spot;
    if (centres) {
      const [r, c] = centres[rng.int(centres.length)];
      spot = near(r, c, preset === 'stadium' ? 0.9 : 1.5);
    } else {
      spot = anyNode();
    }
    const drop = anyNode();
    riders.push({
      id: `P${String(i + 1).padStart(3, '0')}`,
      lat: spot[0],
      lon: spot[1],
      dropLat: drop[0],
      dropLon: drop[1],
    });
  }
  return { network, drivers: fleet, passengers: riders, preset, seed };
}

// ── measuring and comparing ─────────────────────────────────────────────────

function percentile95(sorted) {
  if (!sorted.length) return 0;
  const rank = Math.max(1, Math.ceil((95 * sorted.length) / 100));
  return sorted[rank - 1];
}

/** Turn raw pairs into trips with street routes and metrics, all measured the same way. */
export function evaluate(pairs, { network, drivers, passengers }) {
  const trips = pairs.map(({ passengerIdx, driverIdx }) => {
    const d = drivers[driverIdx];
    const p = passengers[passengerIdx];
    const costMicro = network.costMicroKm(where(d), pickup(p));
    const route = network.path(
      network.nearestNode(d.lat, d.lon),
      network.nearestNode(p.lat, p.lon),
    );
    const path = [[d.lat, d.lon], ...route.map((n) => network.nodes[n]), [p.lat, p.lon]];
    return {
      passengerIdx,
      driverIdx,
      passengerId: p.id,
      driverId: d.id,
      costMicro,
      km: costMicro / MICRO,
      etaMin: (costMicro / MICRO / SPEED_KMH) * 60,
      path,
    };
  });
  const kms = trips.map((t) => t.km).sort((a, b) => a - b);
  const totalMicro = trips.reduce((s, t) => s + t.costMicro, 0);
  return {
    trips,
    metrics: {
      matched: trips.length,
      unmatched: passengers.length - trips.length,
      totalMicro,
      totalKm: totalMicro / MICRO,
      avgKm: trips.length ? totalMicro / MICRO / trips.length : 0,
      avgEtaMin: trips.length ? (totalMicro / MICRO / trips.length / SPEED_KMH) * 60 : 0,
      p95Km: percentile95(kms),
      maxKm: kms.length ? kms[kms.length - 1] : 0,
      maxEtaMin: kms.length ? (kms[kms.length - 1] / SPEED_KMH) * 60 : 0,
    },
  };
}

/** Run every algorithm on the same scenario and rank them. */
export function compare(scenario, keys = ALGORITHMS.map((a) => a.key)) {
  const results = {};
  for (const key of keys) {
    scenario.network.clearCache(); // fair timing: nobody reuses another's routes
    const t0 = performance.now();
    const pairs = MATCHERS[key](scenario.drivers, scenario.passengers, scenario.network);
    const runtimeMs = performance.now() - t0;
    const { trips, metrics } = evaluate(pairs, scenario);
    results[key] = { key, trips, metrics: { ...metrics, runtimeMs } };
  }
  const mostServed = Math.max(...keys.map((k) => results[k].metrics.matched));
  const comparable = keys.filter((k) => results[k].metrics.matched === mostServed);
  const bestTotal = Math.min(...comparable.map((k) => results[k].metrics.totalMicro));
  for (const k of keys) {
    const m = results[k].metrics;
    m.gapPct =
      comparable.includes(k) && bestTotal > 0 ? (m.totalMicro / bestTotal - 1) * 100 : 0;
  }
  const ranking = [...keys].sort(
    (a, b) =>
      results[b].metrics.matched - results[a].metrics.matched ||
      results[a].metrics.totalMicro - results[b].metrics.totalMicro,
  );
  return { results, ranking, best: ranking[0] };
}
