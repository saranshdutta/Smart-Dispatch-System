import heapq
from typing import List, Optional

from algorithms.base import MatchingAlgorithm
from algorithms.common import MICRO, build_trip
from models.driver import Driver
from models.passenger import Passenger
from models.trip import Trip
from utils.distance import haversine_micro_km
from utils.metrics import MetricsCollector
from utils.road_network import RoadNetwork


class HeapMatcher(MatchingAlgorithm):
    """
    Closest-pair-first matching with a min-heap.

    Greedy serves passengers in the order they arrive, so an early passenger
    can grab a driver who was much closer to someone else. This matcher puts
    every (passenger, driver) pair in a min-heap keyed by distance and always
    commits the globally closest pair that is still free.

    Build the heap:      O(P x D)         (heapify is linear)
    Each pop:            O(log(P x D))
    Worst case overall:  O(P x D log(P x D)) — pairs are popped lazily and
                         stale ones (already matched) are skipped.

    Time Complexity:  O(P x D log(P x D))
    Space Complexity: O(P x D)

    Trade-offs:
        + Never lets a far-away request steal a driver from a much closer one
        + Usually beats arrival-order Greedy on total pickup distance
        - Stores every pair, so memory grows fast with fleet size
        - Still a heuristic: it can miss the best overall assignment
    """

    @property
    def name(self) -> str:
        return "Heap Closest-Pair"

    @property
    def time_complexity(self) -> str:
        return "O(P·D log(P·D))"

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

        heap = [
            (
                haversine_micro_km(
                    p.pickup_lat, p.pickup_lon, d.latitude, d.longitude
                ),
                pi,
                di,
            )
            for pi, p in enumerate(passengers)
            for di, d in enumerate(available)
        ]
        heapq.heapify(heap)

        trips: List[Trip] = []
        matched_passengers: set = set()
        matched_drivers: set = set()
        wanted = min(len(passengers), len(available))

        while heap and len(trips) < wanted:
            dist, pi, di = heapq.heappop(heap)
            if pi in matched_passengers or di in matched_drivers:
                continue

            driver = available[di]
            passenger = passengers[pi]
            km = dist / MICRO

            driver.mark_busy()
            passenger.assign_driver(driver.id)
            matched_passengers.add(pi)
            matched_drivers.add(di)
            metrics.record_match(km)
            trips.append(build_trip(self.name, driver, passenger, km))

        return trips
