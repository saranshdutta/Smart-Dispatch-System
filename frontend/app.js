// Dispatch Lab: the page. All the matching happens in engine.js, in your browser.
import { ALGORITHMS, PRESETS, MATCHERS, generateScenario, compare } from './engine.js';

const $ = (sel, root = document) => root.querySelector(sel);
const cssVar = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const COLOR = Object.fromEntries(ALGORITHMS.map((a) => [a.key, cssVar(`--${a.key}`)]));
const REDUCED = window.matchMedia('(prefers-reduced-motion: reduce)');

const KM_PER_SEC = 1.5; // how fast the cars move on screen (1x speed)
const LEAD_IN_KM = -0.4; // a short pause before the cars set off

// ── words ──────────────────────────────────────────────────────────────────

const COPY = {
  greedy: {
    short: 'Closest driver by straight line, riders in order.',
    how: 'Takes riders in the order they asked. Each rider gets the closest free driver, measured as a straight line on the map.',
    good: 'Fast and very simple.',
    weak: 'An early rider can grab a driver who was much closer to someone else. A straight line also ignores closed streets.',
  },
  heap: {
    short: 'Always locks in the closest rider–driver pair first.',
    how: 'Lists every possible rider–driver pair in a heap, a structure that hands over the smallest item quickly. It locks in the closest free pair, again and again, until everyone is matched.',
    good: 'Nobody steals a driver who was right next to someone else.',
    weak: 'Still straight-line distance. It stores every pair, so it gets heavy on big fleets.',
  },
  dijkstra: {
    short: 'Closest driver by real streets, riders in order.',
    how: 'Measures distance the way a car drives it, along open streets, using Dijkstra’s shortest-path algorithm. Riders are still served in the order they asked.',
    good: 'Picks by the distance riders actually wait for, and gives a real route.',
    weak: 'Heavier to run, and the first riders still get first pick.',
  },
  optimal: {
    short: 'Looks at everything at once. Smallest total driving.',
    how: 'The Hungarian algorithm reads the whole table of street distances at once and finds the assignment with the smallest total. No other matching can beat it on total driving.',
    good: 'Provably the least total driving. It is the yardstick for the others.',
    weak: 'Needs the full table of distances, and in theory its work grows fastest as fleets grow. It minimises the total, not the longest single wait.',
  },
};

const METRICS = {
  total: { label: 'Total driving', unit: 'km', get: (m) => m.totalKm, fmt: (v) => v.toFixed(1),
    note: 'Lower is better. Optimal is built to make this number as small as it can be.' },
  avg: { label: 'Average wait', unit: 'min', get: (m) => m.avgEtaMin, fmt: (v) => v.toFixed(1),
    note: 'Time for a driver to reach a rider, averaged over everyone picked up, at 30 km/h.' },
  longest: { label: 'Longest wait', unit: 'min', get: (m) => m.maxEtaMin, fmt: (v) => v.toFixed(1),
    note: 'The unluckiest rider. Optimal shrinks the total, not this, so another method can win here.' },
  time: { label: 'Decision time', unit: 'ms', get: (m) => m.runtimeMs, fmt: (v) => (v < 10 ? v.toFixed(2) : v.toFixed(1)),
    note: 'How long the algorithm itself took to decide, measured on your device. Smaller cities make this very small.' },
};

// ── state ──────────────────────────────────────────────────────────────────

const state = {
  scenario: null,
  result: null,
  K: 0, // the "distance clock": how many km every car has driven so far
  maxKm: 0,
  speed: 1,
  running: false,
  last: 0,
  done: false,
  metric: 'total',
  panels: {},
};

const defaults = { preset: 'uniform', drivers: 30, riders: 24, seed: 7 };

function readUrl() {
  const q = new URLSearchParams(location.search);
  const num = (k, lo, hi, d) => {
    const v = parseInt(q.get(k), 10);
    return Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : d;
  };
  const preset = q.get('situation');
  return {
    preset: preset in PRESETS ? preset : defaults.preset,
    drivers: num('drivers', 4, 80, defaults.drivers),
    riders: num('riders', 3, 70, defaults.riders),
    seed: num('city', 1, 99999, defaults.seed),
  };
}

function writeUrl(c) {
  const q = new URLSearchParams({ situation: c.preset, drivers: c.drivers, riders: c.riders, city: c.seed });
  try {
    history.replaceState(null, '', `?${q}${location.hash}`);
  } catch {
    /* some sandboxes block this; the page works without it */
  }
}

// ── segmented controls ─────────────────────────────────────────────────────

const placers = [];
function makeSeg(host, name, options, value, onChange) {
  host.innerHTML = '';
  const thumb = document.createElement('span');
  thumb.className = 'thumb';
  host.append(thumb);
  const inputs = [];
  for (const o of options) {
    const label = document.createElement('label');
    const input = document.createElement('input');
    input.type = 'radio';
    input.name = name;
    input.value = o.value;
    input.checked = String(o.value) === String(value);
    const span = document.createElement('span');
    span.textContent = o.label;
    label.append(input, span);
    host.append(label);
    inputs.push(input);
    input.addEventListener('change', () => {
      place();
      onChange(o.value);
    });
  }
  function place() {
    const on = inputs.find((i) => i.checked);
    if (!on) return;
    const l = on.parentElement;
    thumb.style.width = `${l.offsetWidth}px`;
    thumb.style.height = `${l.offsetHeight}px`;
    thumb.style.transform = `translate(${l.offsetLeft}px, ${l.offsetTop}px)`;
  }
  thumb.style.transition = 'none';
  place();
  requestAnimationFrame(() => (thumb.style.transition = ''));
  placers.push(place);
  return {
    set(v) {
      inputs.forEach((i) => (i.checked = String(i.value) === String(v)));
      place();
    },
  };
}
const placeAll = () => placers.forEach((p) => p());
window.addEventListener('resize', placeAll);
document.fonts?.ready.then(placeAll);

// ── panels ─────────────────────────────────────────────────────────────────

function buildPanels() {
  const host = $('#panels');
  host.innerHTML = '';
  for (const a of ALGORITHMS) {
    const el = document.createElement('article');
    el.className = 'panel glass';
    el.dataset.key = a.key;
    el.innerHTML = `
      <div class="p-head">
        <h3>${a.name}</h3>
        <span class="rank" data-el="rank"></span>
        <p class="p-how">${COPY[a.key].short}</p>
      </div>
      <div class="map"><canvas role="img" aria-label="${a.name} matching on the city map"></canvas></div>
      <dl class="stats">
        <div class="big"><dt>Total driving</dt><dd><span data-el="km">0.0</span><small>km</small></dd></div>
        <div><dt>Picked up</dt><dd><span data-el="picked">0</span><small data-el="of"></small></dd></div>
        <div><dt>Average wait</dt><dd><span data-el="avg">–</span><small>min</small></dd></div>
      </dl>
      <p class="verdict" data-el="verdict"></p>`;
    host.append(el);
    const canvas = $('canvas', el);
    state.panels[a.key] = {
      key: a.key,
      el,
      canvas,
      ctx: canvas.getContext('2d'),
      size: 0,
      dpr: 1,
      ref: Object.fromEntries([...el.querySelectorAll('[data-el]')].map((n) => [n.dataset.el, n])),
    };
  }
}

function sizePanels() {
  const dpr = Math.min(window.devicePixelRatio || 1, 2.5);
  let changed = false;
  for (const p of Object.values(state.panels)) {
    const size = Math.round(p.canvas.parentElement.clientWidth);
    if (size && (size !== p.size || dpr !== p.dpr)) {
      p.size = size;
      p.dpr = dpr;
      p.canvas.width = Math.round(size * dpr);
      p.canvas.height = Math.round(size * dpr);
      changed = true;
    }
  }
  return changed;
}

// Turn the scenario into screen coordinates and pre-draw the parts that never move.
function preparePanel(p) {
  const { network, drivers, passengers } = state.scenario;
  const res = state.result.results[p.key];
  const S = p.size;
  const pad = S * 0.055;
  const tx = (lon) => pad + ((lon - network.lonMin) / (network.lonMax - network.lonMin)) * (S - 2 * pad);
  const ty = (lat) => pad + ((network.latMax - lat) / (network.latMax - network.latMin)) * (S - 2 * pad);

  p.drivers = drivers.map((d) => [tx(d.lon), ty(d.lat)]);
  p.riders = passengers.map((r) => [tx(r.lon), ty(r.lat)]);
  p.trips = res.trips.map((t) => {
    const pts = t.path.map(([lat, lon]) => [tx(lon), ty(lat)]);
    const cum = [0];
    for (let i = 1; i < pts.length; i++) {
      cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
    }
    return { pts, cum, len: cum[cum.length - 1], km: t.km, driverIdx: t.driverIdx, passengerIdx: t.passengerIdx };
  });
  p.driverHasTrip = new Set(p.trips.map((t) => t.driverIdx));
  p.riderTrip = new Map(p.trips.map((t) => [t.passengerIdx, t]));
  p.maxKm = p.trips.reduce((m, t) => Math.max(m, t.km), 0);

  // static layer: streets and the planned routes, drawn once
  const layer = document.createElement('canvas');
  layer.width = p.canvas.width;
  layer.height = p.canvas.height;
  const g = layer.getContext('2d');
  g.scale(p.dpr, p.dpr);
  g.lineCap = 'round';
  g.lineJoin = 'round';
  g.strokeStyle = 'rgba(255,255,255,0.17)';
  g.lineWidth = 1.3;
  g.beginPath();
  for (const [a, b] of network.edges) {
    const [la, oa] = network.nodes[a];
    const [lb, ob] = network.nodes[b];
    g.moveTo(tx(oa), ty(la));
    g.lineTo(tx(ob), ty(lb));
  }
  g.stroke();
  g.strokeStyle = COLOR[p.key];
  g.globalAlpha = 0.26;
  g.lineWidth = 2.2;
  for (const t of p.trips) {
    g.beginPath();
    t.pts.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
    g.stroke();
  }
  p.layer = layer;

  p.ref.of.textContent = ` of ${passengers.length}`;
  p.canvas.setAttribute('aria-label', `${p.el.querySelector('h3').textContent} matching on the city map`);
}

function pointAlong(t, frac) {
  const target = t.len * frac;
  let i = 1;
  while (i < t.cum.length - 1 && t.cum[i] < target) i++;
  const seg = t.cum[i] - t.cum[i - 1] || 1;
  const k = Math.min(1, Math.max(0, (target - t.cum[i - 1]) / seg));
  const [x0, y0] = t.pts[i - 1];
  const [x1, y1] = t.pts[i];
  return { x: x0 + (x1 - x0) * k, y: y0 + (y1 - y0) * k, seg: i, k };
}

function drawPanel(p, K, now) {
  const { ctx, size: S, dpr } = p;
  const color = COLOR[p.key];
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, S, S);
  ctx.drawImage(p.layer, 0, 0, S, S);
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  // idle drivers: nobody sent them anywhere
  ctx.fillStyle = 'rgba(255,255,255,0.5)';
  p.drivers.forEach(([x, y], i) => {
    if (p.driverHasTrip.has(i)) return;
    ctx.beginPath();
    ctx.arc(x, y, 2.4, 0, Math.PI * 2);
    ctx.fill();
  });

  // riders
  p.riders.forEach(([x, y], i) => {
    const trip = p.riderTrip.get(i);
    if (!trip) {
      ctx.strokeStyle = 'rgba(255,255,255,0.35)'; // nobody is coming
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.arc(x, y, 4.2, 0, Math.PI * 2);
      ctx.stroke();
      return;
    }
    if (K >= trip.km) {
      const age = K - trip.km; // a ripple answers the pickup
      if (age < 0.7) {
        ctx.strokeStyle = color;
        ctx.globalAlpha = (1 - age / 0.7) * 0.75;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.arc(x, y, 5 + (age / 0.7) * 15, 0, Math.PI * 2);
        ctx.stroke();
        ctx.globalAlpha = 1;
      }
    } else {
      const pulse = now ? 0.5 + 0.5 * Math.sin(now / 380 + i) : 0.4;
      ctx.strokeStyle = 'rgba(255,255,255,0.22)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(x, y, 5 + 3 * pulse, 0, Math.PI * 2);
      ctx.stroke();
      ctx.strokeStyle = 'rgba(255,255,255,0.92)';
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.arc(x, y, 4.2, 0, Math.PI * 2);
      ctx.stroke();
    }
  });

  // trips: bright trail behind each car, the car itself, parked cars
  for (const t of p.trips) {
    const dist = Math.max(0, Math.min(t.km, K));
    const frac = t.km > 0 ? dist / t.km : 1;
    const head = pointAlong(t, frac);
    if (frac > 0) {
      for (const [w, a] of [[6, 0.16], [2.6, 0.95]]) {
        ctx.strokeStyle = color;
        ctx.globalAlpha = a;
        ctx.lineWidth = w;
        ctx.beginPath();
        ctx.moveTo(t.pts[0][0], t.pts[0][1]);
        for (let i = 1; i < head.seg; i++) ctx.lineTo(t.pts[i][0], t.pts[i][1]);
        ctx.lineTo(head.x, head.y);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }
    const arrived = frac >= 1;
    ctx.beginPath();
    ctx.arc(head.x, head.y, arrived ? 4.6 : 3.8, 0, Math.PI * 2);
    ctx.fillStyle = arrived ? color : '#fff';
    ctx.shadowColor = color;
    ctx.shadowBlur = arrived ? 6 : 12;
    ctx.fill();
    ctx.shadowBlur = 0;
  }
}

function updateStats(p, K) {
  let driven = 0;
  let picked = 0;
  for (const t of p.trips) {
    driven += Math.max(0, Math.min(t.km, K));
    if (K >= t.km) picked++;
  }
  p.ref.km.textContent = driven.toFixed(1);
  p.ref.picked.textContent = picked;
}

function renderAll(now = 0) {
  for (const p of Object.values(state.panels)) {
    drawPanel(p, state.K, now);
    updateStats(p, state.K);
    const finished = state.K >= p.maxKm;
    if (finished) {
      const m = state.result.results[p.key].metrics;
      p.ref.km.textContent = m.totalKm.toFixed(1);
      p.ref.avg.textContent = m.matched ? m.avgEtaMin.toFixed(1) : '–';
    } else {
      p.ref.avg.textContent = '–';
    }
  }
}

// ── the race loop ──────────────────────────────────────────────────────────

function frame(ts) {
  if (!state.running) return;
  const dt = Math.min(0.05, (ts - state.last) / 1000);
  state.last = ts;
  state.K += dt * KM_PER_SEC * state.speed;
  if (state.K >= state.maxKm) {
    state.K = Infinity;
    state.running = false;
    renderAll(0);
    finish();
    return;
  }
  renderAll(ts);
  requestAnimationFrame(frame);
}

function startRace() {
  resetResults();
  state.done = false;
  if (REDUCED.matches) {
    state.K = Infinity;
    renderAll(0);
    finish();
    return;
  }
  state.K = LEAD_IN_KM;
  state.running = true;
  state.last = performance.now();
  renderAll(state.last);
  requestAnimationFrame(frame);
}

// ── results ────────────────────────────────────────────────────────────────

function resetResults() {
  for (const p of Object.values(state.panels)) {
    p.el.classList.remove('is-best');
    p.ref.rank.classList.remove('show');
    p.ref.verdict.classList.remove('show');
  }
  renderBoard(false);
  $('#insight').textContent = describeScene();
}

function describeScene() {
  const c = readControls();
  return `${PRESETS[c.preset].label}. ${PRESETS[c.preset].note} ${c.drivers} drivers, ${c.riders} riders. Racing…`;
}

const ordinal = (n) => ['1st', '2nd', '3rd', '4th'][n] || `${n + 1}th`;

function finish() {
  state.done = true;
  const { results, ranking } = state.result;
  const bestTotal = Math.min(...ALGORITHMS.map((a) => results[a.key].metrics.totalMicro));
  const mostServed = Math.max(...ALGORITHMS.map((a) => results[a.key].metrics.matched));

  ranking.forEach((key, i) => {
    const p = state.panels[key];
    const m = results[key].metrics;
    const tied = m.matched === mostServed && m.totalMicro === bestTotal;
    p.ref.rank.textContent = ordinal(i);
    p.ref.rank.classList.add('show');
    p.el.classList.toggle('is-best', tied);
    if (m.matched < mostServed) p.ref.verdict.textContent = `Served ${mostServed - m.matched} fewer`;
    else if (tied) p.ref.verdict.textContent = 'Least driving';
    else p.ref.verdict.textContent = `${m.gapPct.toFixed(1)}% more driving`;
    const wait = p.ref.verdict;
    wait.innerHTML = `${wait.textContent}<span class="decide">decided in ${m.runtimeMs < 10 ? m.runtimeMs.toFixed(2) : m.runtimeMs.toFixed(1)} ms</span>`;
    wait.classList.add('show');
    p.canvas.setAttribute(
      'aria-label',
      `${ALGORITHMS.find((a) => a.key === key).name}: ${m.totalKm.toFixed(1)} kilometres of driving, ${m.matched} of ${state.scenario.passengers.length} riders picked up, ranked ${ordinal(i)}.`,
    );
  });

  renderBoard(true);
  $('#insight').textContent = summarise();
}

function summarise() {
  const { results } = state.result;
  const best = ALGORITHMS.map((a) => a.key).reduce((b, k) => (results[k].metrics.totalMicro < results[b].metrics.totalMicro ? k : b), 'optimal');
  const worstGap = Math.max(...ALGORITHMS.map((a) => results[a.key].metrics.gapPct));
  if (worstGap < 0.05) return 'All four made the same total here. Try Rush hour or a bigger city to see them pull apart.';
  const g = results.greedy.metrics;
  const b = results[best].metrics;
  const extra = g.totalKm - b.totalKm;
  if (extra <= 0.0005) {
    const loser = ALGORITHMS.map((a) => a.key).reduce((w, k) => (results[k].metrics.gapPct > results[w].metrics.gapPct ? k : w), 'greedy');
    return `${ALGORITHMS.find((a) => a.key === loser).name} drove ${results[loser].metrics.gapPct.toFixed(1)}% more than the best method on this city.`;
  }
  const minutes = Math.round((extra / 30) * 60);
  return `Greedy drove ${g.gapPct.toFixed(1)}% more than ${ALGORITHMS.find((a) => a.key === best).name}: ${extra.toFixed(1)} km extra, about ${minutes} extra ${minutes === 1 ? 'minute' : 'minutes'} of waiting added up across all riders.`;
}

function renderBoard(ready) {
  const metric = METRICS[state.metric];
  const rows = ALGORITHMS.map((a) => ({ a, v: metric.get(state.result.results[a.key].metrics) }));
  rows.sort((x, y) => x.v - y.v);
  const max = Math.max(...rows.map((r) => r.v), 1e-9);
  const best = rows[0].v;
  const host = $('#bars');
  host.innerHTML = '';
  rows.forEach(({ a, v }) => {
    const li = document.createElement('li');
    li.style.setProperty('--c', COLOR[a.key]);
    const extra = best > 0 && v > best * 1.0005 ? `+${((v / best - 1) * 100).toFixed(1)}% vs best` : 'best';
    li.innerHTML = `
      <span class="name">${a.name}</span>
      <span class="track"><span class="fill"></span></span>
      <span class="val">${ready ? `${metric.fmt(v)} ${metric.unit}<small>${extra}</small>` : '–'}</span>`;
    host.append(li);
    if (ready) {
      const fill = $('.fill', li);
      requestAnimationFrame(() => requestAnimationFrame(() => (fill.style.width = `${Math.max(3, (v / max) * 100)}%`)));
    }
  });
  $('#board-note').textContent = metric.note;
}

// ── the city behind the glass ──────────────────────────────────────────────

function paintBackground() {
  const net = state.scenario?.network;
  const cv = $('#city-bg');
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const W = window.innerWidth;
  const H = window.innerHeight;
  cv.width = Math.round(W * dpr);
  cv.height = Math.round(H * dpr);
  const g = cv.getContext('2d');
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, W, H);
  if (!net) return;
  const span = Math.max(W, H) * 1.5;
  g.translate(W / 2, H / 2);
  g.rotate(-0.16);
  g.translate(-span / 2, -span / 2);
  const tx = (lon) => ((lon - net.lonMin) / (net.lonMax - net.lonMin)) * span;
  const ty = (lat) => ((net.latMax - lat) / (net.latMax - net.latMin)) * span;
  g.strokeStyle = 'rgba(190,205,255,0.10)';
  g.lineWidth = 1.2;
  g.beginPath();
  for (const [a, b] of net.edges) {
    const [la, oa] = net.nodes[a];
    const [lb, ob] = net.nodes[b];
    g.moveTo(tx(oa), ty(la));
    g.lineTo(tx(ob), ty(lb));
  }
  g.stroke();
  g.fillStyle = 'rgba(190,205,255,0.16)';
  for (const [la, lo] of net.nodes) {
    g.beginPath();
    g.arc(tx(lo), ty(la), 2, 0, Math.PI * 2);
    g.fill();
  }
}

// ── controls ───────────────────────────────────────────────────────────────

function readControls() {
  return {
    preset: $('#preset-seg input:checked')?.value || defaults.preset,
    drivers: +$('#in-drivers').value,
    riders: +$('#in-riders').value,
    seed: Math.max(1, Math.min(99999, parseInt($('#in-seed').value, 10) || 1)),
  };
}

function newRace() {
  const c = readControls();
  writeUrl(c);
  state.scenario = generateScenario({ drivers: c.drivers, passengers: c.riders, seed: c.seed, preset: c.preset });
  state.result = compare(state.scenario);
  state.maxKm = Math.max(0, ...ALGORITHMS.flatMap((a) => state.result.results[a.key].trips.map((t) => t.km)));
  sizePanels();
  for (const p of Object.values(state.panels)) preparePanel(p);
  paintBackground();
  startRace();
}

let debounce;
function later(fn, ms = 220) {
  clearTimeout(debounce);
  debounce = setTimeout(fn, ms);
}

function setupControls() {
  const init = readUrl();
  $('#in-drivers').value = init.drivers;
  $('#in-riders').value = init.riders;
  $('#in-seed').value = init.seed;
  $('#out-drivers').textContent = init.drivers;
  $('#out-riders').textContent = init.riders;

  makeSeg(
    $('#preset-seg'),
    'preset',
    Object.entries(PRESETS).map(([value, p]) => ({ value, label: p.label })),
    init.preset,
    () => newRace(),
  );
  makeSeg($('#speed-seg'), 'speed', [1, 2, 4].map((v) => ({ value: v, label: `${v}×` })), 1, (v) => (state.speed = +v));
  makeSeg(
    $('#metric-seg'),
    'metric',
    Object.entries(METRICS).map(([value, m]) => ({ value, label: m.label })),
    state.metric,
    (v) => {
      state.metric = v;
      renderBoard(state.done);
    },
  );

  for (const id of ['drivers', 'riders']) {
    $(`#in-${id}`).addEventListener('input', (e) => {
      $(`#out-${id}`).textContent = e.target.value;
      later(newRace);
    });
  }
  $('#in-seed').addEventListener('change', newRace);
  $('#btn-city').addEventListener('click', () => {
    $('#in-seed').value = 1 + Math.floor(Math.random() * 9999);
    newRace();
  });
  $('#btn-replay').addEventListener('click', startRace);
}

// ── speed test ─────────────────────────────────────────────────────────────

const SPEED_SIZES = [10, 25, 50, 100, 200, 400];
const speedData = { sizes: [], ms: Object.fromEntries(ALGORITHMS.map((a) => [a.key, []])) };

const fmtMs = (v) => (v < 0.01 ? v.toFixed(3) : v < 1 ? v.toFixed(2) : v < 100 ? v.toFixed(1) : Math.round(v).toString());
const tick = () => new Promise((r) => setTimeout(r, 20));

// Browsers only report time in coarse steps, so very fast runs are repeated
// until the batch is long enough to measure, then divided by the repeat count.
function timeOne(key, sc) {
  let reps = 1;
  for (;;) {
    const t0 = performance.now();
    for (let i = 0; i < reps; i++) {
      sc.network.clearCache();
      MATCHERS[key](sc.drivers, sc.passengers, sc.network);
    }
    const total = performance.now() - t0;
    if (total >= 8 || reps >= 4096) return total / reps;
    reps *= 4;
  }
}

async function runSpeedTest() {
  const btn = $('#btn-speed');
  const status = $('#speed-status');
  btn.disabled = true;
  speedData.sizes = [];
  for (const a of ALGORITHMS) speedData.ms[a.key] = [];
  drawSpeedChart();

  // warm-up so the first timing is not the browser compiling the code
  const warm = generateScenario({ drivers: 12, passengers: 10, seed: 1 });
  for (const a of ALGORITHMS) MATCHERS[a.key](warm.drivers, warm.passengers, warm.network);

  for (const n of SPEED_SIZES) {
    status.textContent = `Testing ${n} riders…`;
    await tick();
    const sc = generateScenario({ drivers: Math.ceil(n * 1.25), passengers: n, seed: 11 });
    for (const a of ALGORITHMS) {
      const runs = [];
      for (let r = 0; r < 3; r++) runs.push(timeOne(a.key, sc));
      runs.sort((x, y) => x - y);
      speedData.ms[a.key].push(Math.max(runs[1], 0.001)); // median of three
    }
    speedData.sizes.push(n);
    drawSpeedChart();
    await tick();
  }
  const slowest = ALGORITHMS.reduce((s, a) => (speedData.ms[a.key].at(-1) > speedData.ms[s].at(-1) ? a.key : s), 'greedy');
  const fastest = ALGORITHMS.reduce((s, a) => (speedData.ms[a.key].at(-1) < speedData.ms[s].at(-1) ? a.key : s), 'greedy');
  const name = (k) => ALGORITHMS.find((a) => a.key === k).name;
  status.textContent = `Done, on your device. At 400 riders ${name(fastest)} took ${fmtMs(speedData.ms[fastest].at(-1))} ms and ${name(slowest)} took ${fmtMs(speedData.ms[slowest].at(-1))} ms.`;
  btn.disabled = false;
  btn.textContent = 'Run it again';
}

function drawSpeedChart() {
  const svg = $('#speed-chart');
  const W = Math.max(320, Math.round(svg.parentElement.clientWidth || 760));
  const H = Math.round(Math.min(380, Math.max(270, W * 0.4)));
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const narrow = W < 560;
  const m = { l: narrow ? 56 : 62, r: narrow ? 86 : 112, t: 14, b: 54 };
  const iw = W - m.l - m.r;
  const ih = H - m.t - m.b;
  const n = SPEED_SIZES.length;
  const x = (i) => m.l + (iw * i) / (n - 1);

  const all = ALGORITHMS.flatMap((a) => speedData.ms[a.key]);
  const lo = all.length ? Math.pow(10, Math.floor(Math.log10(Math.min(...all)))) : 0.1;
  const hi = all.length ? Math.pow(10, Math.ceil(Math.log10(Math.max(...all)))) : 100;
  const yMin = Math.min(lo, hi / 10);
  const yMax = Math.max(hi, yMin * 10);
  const y = (v) => m.t + ih - ((Math.log10(v) - Math.log10(yMin)) / (Math.log10(yMax) - Math.log10(yMin))) * ih;

  let out = '';
  for (let v = yMin; v <= yMax * 1.0001; v *= 10) {
    out += `<line class="grid-line" x1="${m.l}" x2="${W - m.r}" y1="${y(v)}" y2="${y(v)}"/>`;
    out += `<text class="axis-text" x="${m.l - 10}" y="${y(v) + 4}" text-anchor="end">${fmtMs(v)} ms</text>`;
  }
  SPEED_SIZES.forEach((s, i) => {
    out += `<text class="axis-text" x="${x(i)}" y="${H - m.b + 22}" text-anchor="middle">${s}</text>`;
  });
  out += `<text class="axis-title" x="${m.l + iw / 2}" y="${H - 8}" text-anchor="middle">Riders in the city (drivers: 25% more)</text>`;

  if (!all.length) {
    out += `<text class="empty" x="${m.l + iw / 2}" y="${m.t + ih / 2}" text-anchor="middle">Run the test to draw the chart.</text>`;
  }

  const labels = [];
  for (const a of ALGORITHMS) {
    const vals = speedData.ms[a.key];
    if (!vals.length) continue;
    const pts = vals.map((v, i) => `${x(i)},${y(v)}`).join(' ');
    out += `<polyline class="series" points="${pts}" stroke="${COLOR[a.key]}"/>`;
    vals.forEach((v, i) => (out += `<circle cx="${x(i)}" cy="${y(v)}" r="3.4" fill="${COLOR[a.key]}"/>`));
    labels.push({ a, y: y(vals.at(-1)), v: vals.at(-1), x: x(vals.length - 1) });
  }
  labels.sort((p, q) => p.y - q.y);
  for (let i = 1; i < labels.length; i++) labels[i].y = Math.max(labels[i].y, labels[i - 1].y + 30);
  for (const l of labels) {
    out += `<text class="end-label" x="${l.x + 12}" y="${l.y + 2}" fill="${COLOR[l.a.key]}">${l.a.name}</text>`;
    out += `<text class="axis-text" x="${l.x + 12}" y="${l.y + 17}">${fmtMs(l.v)} ms</text>`;
  }
  svg.innerHTML = `<title id="chart-title">Decision time against city size for each algorithm</title>${out}`;

  const table = $('#speed-table');
  table.innerHTML = `<thead><tr><th scope="col">Riders</th>${ALGORITHMS.map((a) => `<th scope="col">${a.name} (ms)</th>`).join('')}</tr></thead><tbody>${speedData.sizes
    .map((s, i) => `<tr><td>${s}</td>${ALGORITHMS.map((a) => `<td>${fmtMs(speedData.ms[a.key][i])}</td>`).join('')}</tr>`)
    .join('')}</tbody>`;
}

// ── learn section ──────────────────────────────────────────────────────────

function buildLearn() {
  $('#learn-list').innerHTML = ALGORITHMS.map(
    (a) => `
    <div class="how-row" style="--c:${COLOR[a.key]}">
      <div><h3>${a.name}</h3><p class="cx">Time: ${a.time}</p></div>
      <p>${COPY[a.key].how}</p>
      <div class="pros"><p><b>Good at:</b> ${COPY[a.key].good}</p><p><b>Weak at:</b> ${COPY[a.key].weak}</p></div>
    </div>`,
  ).join('');
}

// ── start ──────────────────────────────────────────────────────────────────

buildPanels();
buildLearn();
setupControls();
drawSpeedChart();
$('#btn-speed').addEventListener('click', runSpeedTest);
// run the speed test once by itself when the section first scrolls into view
if ('IntersectionObserver' in window) {
  const watcher = new IntersectionObserver((entries) => {
    if (entries.some((e) => e.isIntersecting)) {
      watcher.disconnect();
      if (!speedData.sizes.length) runSpeedTest();
    }
  }, { threshold: 0.4 });
  watcher.observe($('#speed-chart'));
}
newRace();

// Lets a script (screenshots, demo GIF) jump the race to any moment.
window.dispatchLab = {
  maxKm: () => state.maxKm,
  seek(km) {
    state.running = false;
    state.K = km;
    renderAll(0);
    if (km >= state.maxKm) finish();
    else resetResults();
  },
};

let resizeTimer;
window.addEventListener('resize', () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    if (!state.scenario) return;
    if (sizePanels()) for (const p of Object.values(state.panels)) preparePanel(p);
    paintBackground();
    drawSpeedChart();
    if (!state.running) renderAll(0);
  }, 120);
});
$('#btn-speed').textContent = 'Run speed test';
