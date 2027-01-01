"""
A small synthetic city: a grid of intersections joined by streets.

Some streets are closed at random (think rivers, parks, one-way blocks), but
the city is always fully connected, so every place can reach every other place.

Distances on the network are kept as *integers* (metres for street lengths,
micro-kilometres for full trip costs). Integer maths gives exactly the same
answer in Python and in the JavaScript port, so the two engines can be tested
against each other without rounding surprises.
"""

import heapq
import random
from typing import Dict, List, Optional, Tuple

from utils.distance import haversine_distance, haversine_micro_km

# Default city: roughly 11 km x 12 km around central Delhi.
DEFAULT_BOUNDS = (28.58, 28.68, 77.15, 77.27)  # lat_min, lat_max, lon_min, lon_max

MICRO = 1_000_000  # micro-kilometres in a kilometre


def to_micro_km(km: float) -> int:
    """Round a distance in km to whole micro-kilometres (1 micro-km = 1 mm)."""
    return int(km * MICRO + 0.5)


class RoadNetwork:
    """Grid road network with a few closed streets. Always connected."""

    def __init__(
        self,
        rows: int = 18,
        cols: int = 18,
        bounds: Tuple[float, float, float, float] = DEFAULT_BOUNDS,
        seed: int = 0,
        closure_rate: float = 0.12,
    ):
        if rows < 2 or cols < 2:
            raise ValueError("A road network needs at least 2 rows and 2 columns.")
        self.rows = rows
        self.cols = cols
        self.lat_min, self.lat_max, self.lon_min, self.lon_max = bounds
        self.seed = seed
        self.closure_rate = closure_rate

        self.nodes: List[Tuple[float, float]] = []
        for r in range(rows):
            lat = self.lat_min + (self.lat_max - self.lat_min) * r / (rows - 1)
            for c in range(cols):
                lon = self.lon_min + (self.lon_max - self.lon_min) * c / (cols - 1)
                self.nodes.append((lat, lon))

        self.edges: List[Tuple[int, int, int]] = []  # (a, b, length in metres)
        self.adj: List[List[Tuple[int, int]]] = [[] for _ in self.nodes]
        self._build_streets()
        self._dist_cache: Dict[int, List[int]] = {}

    # ── construction ────────────────────────────────────────────────────────

    def node_id(self, r: int, c: int) -> int:
        return r * self.cols + c

    def _street_length_m(self, a: int, b: int) -> int:
        (la, oa), (lb, ob) = self.nodes[a], self.nodes[b]
        return max(1, int(haversine_distance(la, oa, lb, ob) * 1000 + 0.5))

    def _build_streets(self) -> None:
        candidates: List[Tuple[int, int]] = []
        for r in range(self.rows):
            for c in range(self.cols):
                if c + 1 < self.cols:
                    candidates.append((self.node_id(r, c), self.node_id(r, c + 1)))
                if r + 1 < self.rows:
                    candidates.append((self.node_id(r, c), self.node_id(r + 1, c)))

        rng = random.Random(self.seed)
        rng.shuffle(candidates)

        parent = list(range(len(self.nodes)))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        # A street is always kept if it is needed to keep the city connected
        # (it joins two separate parts). Every other street stays open with
        # probability 1 - closure_rate.
        kept = []
        for a, b in candidates:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb
                kept.append((a, b))
            elif rng.random() >= self.closure_rate:
                kept.append((a, b))

        kept.sort()
        for a, b in kept:
            w = self._street_length_m(a, b)
            self.edges.append((a, b, w))
            self.adj[a].append((b, w))
            self.adj[b].append((a, w))

    # ── lookups ─────────────────────────────────────────────────────────────

    def nearest_node(self, lat: float, lon: float) -> int:
        """Closest intersection to a point (by grid position)."""
        dlat = (self.lat_max - self.lat_min) / (self.rows - 1)
        dlon = (self.lon_max - self.lon_min) / (self.cols - 1)
        r = int((lat - self.lat_min) / dlat + 0.5)
        c = int((lon - self.lon_min) / dlon + 0.5)
        r = min(max(r, 0), self.rows - 1)
        c = min(max(c, 0), self.cols - 1)
        return self.node_id(r, c)

    def snap_micro_km(self, lat: float, lon: float, node: int) -> int:
        """Straight-line distance from a point to an intersection, in micro-km."""
        nlat, nlon = self.nodes[node]
        return haversine_micro_km(lat, lon, nlat, nlon)

    # ── shortest paths ──────────────────────────────────────────────────────

    def distances_from(self, source: int) -> List[int]:
        """Dijkstra: street distance in metres from `source` to every node."""
        cached = self._dist_cache.get(source)
        if cached is not None:
            return cached
        inf = 1 << 60
        dist = [inf] * len(self.nodes)
        dist[source] = 0
        heap = [(0, source)]
        while heap:
            d, u = heapq.heappop(heap)
            if d > dist[u]:
                continue
            for v, w in self.adj[u]:
                nd = d + w
                if nd < dist[v]:
                    dist[v] = nd
                    heapq.heappush(heap, (nd, v))
        self._dist_cache[source] = dist
        return dist

    def clear_cache(self) -> None:
        """Forget cached street distances (so timings start from a cold cache)."""
        self._dist_cache.clear()

    def path(self, source: int, target: int) -> List[int]:
        """Shortest street route from `source` to `target` as a list of nodes."""
        inf = 1 << 60
        dist = [inf] * len(self.nodes)
        prev = [-1] * len(self.nodes)
        dist[source] = 0
        heap = [(0, source)]
        while heap:
            d, u = heapq.heappop(heap)
            if d > dist[u]:
                continue
            if u == target:
                break
            for v, w in self.adj[u]:
                nd = d + w
                if nd < dist[v]:
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(heap, (nd, v))
        route = [target]
        while route[-1] != source:
            route.append(prev[route[-1]])
        route.reverse()
        return route

    def cost_micro_km(
        self, a: Tuple[float, float], b: Tuple[float, float]
    ) -> int:
        """Trip cost from point a to point b: walk to the street, drive, walk off."""
        na = self.nearest_node(*a)
        nb = self.nearest_node(*b)
        street = self.distances_from(na)[nb] * 1000  # metres -> micro-km
        return self.snap_micro_km(a[0], a[1], na) + street + self.snap_micro_km(b[0], b[1], nb)

    def cost_matrix(
        self,
        passengers: List[Tuple[float, float]],
        drivers: List[Tuple[float, float]],
    ) -> List[List[int]]:
        """cost[p][d] = road cost in micro-km from driver d to passenger p."""
        return [[self.cost_micro_km(d, p) for d in drivers] for p in passengers]

    # ── export ──────────────────────────────────────────────────────────────

    def to_dict(self) -> dict:
        return {
            "rows": self.rows,
            "cols": self.cols,
            "bounds": [self.lat_min, self.lat_max, self.lon_min, self.lon_max],
            "seed": self.seed,
            "nodes": [[lat, lon] for lat, lon in self.nodes],
            "edges": [[a, b, w] for a, b, w in self.edges],
        }
