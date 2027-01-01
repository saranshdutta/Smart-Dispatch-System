// Run with:  npm test      (needs Node 20+, no packages to install)
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import {
  ALGORITHMS,
  MATCHERS,
  RoadNetwork,
  MinHeap,
  compare,
  evaluate,
  generateScenario,
  haversineMicroKm,
  hungarian,
  makeRng,
} from './engine.js';

const fixture = JSON.parse(
  readFileSync(new URL('../tests/fixtures/parity.json', import.meta.url), 'utf8'),
);

// ── the big one: same matches as the Python engine ─────────────────────────

function scenarioFromCase(c) {
  return {
    network: RoadNetwork.fromData(c.network),
    drivers: c.drivers,
    passengers: c.passengers,
  };
}

function pairIds(pairs, sc) {
  return pairs
    .map((p) => [sc.passengers[p.passengerIdx].id, sc.drivers[p.driverIdx].id])
    .sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
}

for (const c of fixture.cases) {
  for (const key of ['greedy', 'heap', 'dijkstra']) {
    test(`parity: ${key} makes the same matches as Python (${c.name})`, () => {
      const sc = scenarioFromCase(c);
      const pairs = MATCHERS[key](sc.drivers, sc.passengers, sc.network);
      assert.deepEqual(pairIds(pairs, sc), c.expected[key].pairs);
      assert.equal(evaluate(pairs, sc).metrics.totalMicro, c.expected[key].totalMicro);
    });
  }

  test(`parity: optimal reaches the same best total as Python (${c.name})`, () => {
    // Several assignments can tie for best, so compare the total, not the pairs.
    const sc = scenarioFromCase(c);
    const pairs = MATCHERS.optimal(sc.drivers, sc.passengers, sc.network);
    assert.equal(evaluate(pairs, sc).metrics.totalMicro, c.expected.optimal.totalMicro);
    assert.equal(new Set(pairs.map((p) => p.driverIdx)).size, pairs.length);
    assert.equal(new Set(pairs.map((p) => p.passengerIdx)).size, pairs.length);
  });
}

test('parity: network loaded from Python has the same streets we would measure', () => {
  const c = fixture.cases[0];
  const net = RoadNetwork.fromData(c.network);
  for (const [a, b, w] of c.network.edges.slice(0, 40)) {
    const [la, oa] = net.nodes[a];
    const [lb, ob] = net.nodes[b];
    const metres = Math.max(1, Math.floor(haversineMicroKm(la, oa, lb, ob) / 1000 + 0.5));
    // Within 1 m: the metre length is rounded from km, micro-km from km too.
    assert.ok(Math.abs(metres - w) <= 1, `street ${a}-${b}: ${metres} vs ${w}`);
  }
});

// ── Hungarian algorithm ────────────────────────────────────────────────────

function bruteForce(cost) {
  const n = cost.length;
  const m = cost[0].length;
  let best = Infinity;
  const used = new Array(m).fill(false);
  (function go(i, sum) {
    if (sum >= best) return;
    if (i === n) {
      best = sum;
      return;
    }
    for (let j = 0; j < m; j++) {
      if (used[j]) continue;
      used[j] = true;
      go(i + 1, sum + cost[i][j]);
      used[j] = false;
    }
  })(0, 0);
  return best;
}

test('hungarian matches brute force on 300 random tables', () => {
  const rng = makeRng(99);
  for (let t = 0; t < 300; t++) {
    const n = 1 + rng.int(5);
    const m = n + rng.int(3);
    const cost = Array.from({ length: n }, () =>
      Array.from({ length: m }, () => rng.int(50)),
    );
    const chosen = hungarian(cost);
    assert.equal(new Set(chosen).size, n, 'each row gets its own column');
    const total = chosen.reduce((s, j, i) => s + cost[i][j], 0);
    assert.equal(total, bruteForce(cost));
  }
});

test('hungarian refuses a table with more rows than columns', () => {
  assert.throws(() => hungarian([[1], [2]]));
});

test('hungarian handles an empty table', () => {
  assert.deepEqual(hungarian([]), []);
});

// ── heap ───────────────────────────────────────────────────────────────────

test('MinHeap pops in sorted order and breaks ties by the next field', () => {
  const rng = makeRng(5);
  const h = new MinHeap();
  const items = Array.from({ length: 200 }, () => [rng.int(20), rng.int(20), rng.int(20)]);
  items.forEach((i) => h.push(i));
  const out = [];
  while (h.size) out.push(h.pop());
  const sorted = [...items].sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]);
  assert.deepEqual(out, sorted);
});

// ── the city ───────────────────────────────────────────────────────────────

test('generated cities are always connected', () => {
  for (let seed = 0; seed < 25; seed++) {
    const net = new RoadNetwork({ seed });
    const dist = net.distancesFrom(0);
    assert.ok(dist.every(Number.isFinite), `seed ${seed} left part of the city cut off`);
  }
});

test('the same seed builds the same city', () => {
  const a = new RoadNetwork({ seed: 4 });
  const b = new RoadNetwork({ seed: 4 });
  assert.deepEqual(a.edges, b.edges);
  assert.notDeepEqual(a.edges, new RoadNetwork({ seed: 5 }).edges);
});

test('street routes start and end where asked and add up to the distance', () => {
  const net = new RoadNetwork({ seed: 2 });
  const route = net.path(0, net.nodes.length - 1);
  assert.equal(route[0], 0);
  assert.equal(route.at(-1), net.nodes.length - 1);
  const w = new Map(net.edges.flatMap(([a, b, m]) => [[`${a}-${b}`, m], [`${b}-${a}`, m]]));
  const metres = route.slice(1).reduce((s, n, i) => s + w.get(`${route[i]}-${n}`), 0);
  assert.equal(metres, net.distancesFrom(0)[net.nodes.length - 1]);
});

// ── scenarios and comparing ────────────────────────────────────────────────

test('scenarios are repeatable for a seed', () => {
  const a = generateScenario({ seed: 3, preset: 'hotspot' });
  const b = generateScenario({ seed: 3, preset: 'hotspot' });
  assert.deepEqual(a.drivers, b.drivers);
  assert.deepEqual(a.passengers, b.passengers);
});

test('every preset builds a scenario with the asked-for sizes', () => {
  for (const preset of ['uniform', 'hotspot', 'stadium', 'airport']) {
    const sc = generateScenario({ drivers: 12, passengers: 9, seed: 6, preset });
    assert.equal(sc.drivers.length, 12);
    assert.equal(sc.passengers.length, 9);
  }
});

test('optimal never loses: 40 seeds x 4 presets', () => {
  for (const preset of ['uniform', 'hotspot', 'stadium', 'airport']) {
    for (let seed = 1; seed <= 40; seed++) {
      const sc = generateScenario({ drivers: 20, passengers: 16, seed, preset });
      const out = compare(sc);
      const best = out.results.optimal.metrics.totalMicro;
      for (const a of ALGORITHMS) {
        assert.ok(
          out.results[a.key].metrics.totalMicro >= best,
          `${a.key} beat optimal (seed ${seed}, ${preset})`,
        );
      }
      assert.equal(out.results.optimal.metrics.gapPct, 0);
    }
  }
});

test('compare handles more passengers than drivers', () => {
  const sc = generateScenario({ drivers: 5, passengers: 9, seed: 8 });
  const out = compare(sc);
  for (const a of ALGORITHMS) {
    assert.equal(out.results[a.key].metrics.matched, 5);
    assert.equal(out.results[a.key].metrics.unmatched, 4);
  }
});

test('trip routes start at the driver and end at the passenger', () => {
  const sc = generateScenario({ drivers: 6, passengers: 4, seed: 9 });
  const { results } = compare(sc);
  for (const t of results.optimal.trips) {
    assert.deepEqual(t.path[0], [sc.drivers[t.driverIdx].lat, sc.drivers[t.driverIdx].lon]);
    assert.deepEqual(t.path.at(-1), [sc.passengers[t.passengerIdx].lat, sc.passengers[t.passengerIdx].lon]);
  }
});
