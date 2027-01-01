from typing import List, Optional

from algorithms.base import MatchingAlgorithm
from algorithms.common import MICRO, build_trip, points
from models.driver import Driver
from models.passenger import Passenger
from models.trip import Trip
from utils.metrics import MetricsCollector
from utils.road_network import DEFAULT_BOUNDS, RoadNetwork


def hungarian(cost: List[List[int]]) -> List[int]:
    """
    Hungarian algorithm (Kuhn-Munkres): the cheapest way to assign every row
    to its own column.

    `cost` is an n x m table of whole numbers with n <= m. Returns a list where
    entry i is the column chosen for row i.

    Idea in one line: keep a "price" for every row and column, and raise prices
    until a set of zero-cost pairs exists that covers every row. That set is
    optimal. Uses whole numbers only, so the answer is exact.

    Time Complexity:  O(n^2 x m)
    Space Complexity: O(n + m)
    """
    n = len(cost)
    if n == 0:
        return []
    m = len(cost[0])
    if n > m:
        raise ValueError("hungarian() needs at least as many columns as rows")

    inf = 1 << 60
    u = [0] * (n + 1)
    v = [0] * (m + 1)
    owner = [0] * (m + 1)  # owner[j] = row currently assigned to column j (1-based)
    way = [0] * (m + 1)

    for i in range(1, n + 1):
        owner[0] = i
        j0 = 0
        min_slack = [inf] * (m + 1)
        used = [False] * (m + 1)
        while True:
            used[j0] = True
            i0 = owner[j0]
            delta = inf
            j1 = 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < min_slack[j]:
                        min_slack[j] = cur
                        way[j] = j0
                    if min_slack[j] < delta:
                        delta = min_slack[j]
                        j1 = j
            for j in range(m + 1):
                if used[j]:
                    u[owner[j]] += delta
                    v[j] -= delta
                else:
                    min_slack[j] -= delta
            j0 = j1
            if owner[j0] == 0:
                break
        while True:
            j1 = way[j0]
            owner[j0] = owner[j1]
            j0 = j1
            if j0 == 0:
                break

    result = [-1] * n
    for j in range(1, m + 1):
        if owner[j]:
            result[owner[j] - 1] = j - 1
    return result


class OptimalMatcher(MatchingAlgorithm):
    """
    Globally optimal matching: the assignment with the smallest *total* street
    distance, found with the Hungarian algorithm.

    Greedy-style matchers decide one passenger at a time and can leave later
    passengers with bad leftovers. The Hungarian algorithm looks at the whole
    table of costs at once, so no other assignment can beat its total.

    Cost table (Dijkstra runs):  O(P x (V + E) log V + P x D)
    Hungarian algorithm:         O(min(P,D)^2 x max(P,D))

    Time Complexity:  O(min(P,D)^2 x max(P,D))  plus the cost table
    Space Complexity: O(P x D)

    Trade-offs:
        + Provably the lowest total pickup distance — the benchmark baseline
        - Cubic time, so it slows down on very large fleets
        - Minimises the total, not the longest individual wait
    """

    @property
    def name(self) -> str:
        return "Optimal (Hungarian)"

    @property
    def time_complexity(self) -> str:
        return "O(n²·m)"

    @property
    def space_complexity(self) -> str:
        return "O(P·D)"

    def match(
        self,
        drivers: List[Driver],
        passengers: List[Passenger],
        metrics: MetricsCollector,
        network: Optional[RoadNetwork] = None,
    ) -> List[Trip]:
        available = [d for d in drivers if d.available]
        if not available or not passengers:
            return []

        if network is None:
            network = RoadNetwork(bounds=DEFAULT_BOUNDS)

        table = network.cost_matrix(points(passengers), points(available))  # [p][d]

        if len(passengers) <= len(available):
            chosen = hungarian(table)
            pairs = [(pi, di) for pi, di in enumerate(chosen)]
        else:
            flipped = [[table[pi][di] for pi in range(len(passengers))] for di in range(len(available))]
            chosen = hungarian(flipped)
            pairs = [(pi, di) for di, pi in enumerate(chosen)]

        pairs.sort()  # report trips in passenger order
        trips: List[Trip] = []
        for pi, di in pairs:
            driver = available[di]
            passenger = passengers[pi]
            km = table[pi][di] / MICRO
            driver.mark_busy()
            passenger.assign_driver(driver.id)
            metrics.record_match(km)
            trips.append(build_trip(self.name, driver, passenger, km))
        return trips
