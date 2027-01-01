from typing import List, Optional

from algorithms.base import MatchingAlgorithm
from algorithms.common import MICRO, build_trip
from models.driver import Driver
from models.passenger import Passenger
from models.trip import Trip
from utils.metrics import MetricsCollector
from utils.road_network import DEFAULT_BOUNDS, RoadNetwork


class DijkstraMatcher(MatchingAlgorithm):
    """
    Nearest driver by *street* distance, found with Dijkstra's algorithm.

    Straight-line distance lies: a driver 1 km away across a river may be
    8 km away by road. For each passenger (in arrival order) this matcher runs
    Dijkstra from the pickup intersection and picks the available driver with
    the shortest street route.

    One Dijkstra run:   O((V + E) log V)   V = intersections, E = streets
    Per passenger:      one run (cached per intersection) + O(D) to compare
    Total:              O(P x ((V + E) log V + D))

    Time Complexity:  O(P x ((V + E) log V + D))
    Space Complexity: O(V + E)

    Trade-offs:
        + Matches by the distance passengers actually wait for
        + Gives a real street route for each trip
        - Much heavier than straight-line Greedy
        - Still serves passengers in arrival order, so it is not globally optimal
    """

    @property
    def name(self) -> str:
        return "Dijkstra Road Routing"

    @property
    def time_complexity(self) -> str:
        return "O(P·((V+E) log V + D))"

    @property
    def space_complexity(self) -> str:
        return "O(V + E)"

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

        trips: List[Trip] = []
        used: set = set()

        for passenger in passengers:
            if len(used) == len(available):
                break

            pickup = (passenger.pickup_lat, passenger.pickup_lon)
            best_di = -1
            best_cost = 1 << 62
            for di, driver in enumerate(available):
                if di in used:
                    continue
                cost = network.cost_micro_km((driver.latitude, driver.longitude), pickup)
                if cost < best_cost:
                    best_cost = cost
                    best_di = di

            if best_di < 0:
                continue

            driver = available[best_di]
            km = best_cost / MICRO
            driver.mark_busy()
            passenger.assign_driver(driver.id)
            used.add(best_di)
            metrics.record_match(km)
            trips.append(build_trip(self.name, driver, passenger, km))

        return trips
