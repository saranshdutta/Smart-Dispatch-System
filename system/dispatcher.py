from typing import Dict, List, Optional

from algorithms.base import MatchingAlgorithm
from algorithms.dijkstra import DijkstraMatcher
from algorithms.greedy import GreedyMatcher
from algorithms.heap_match import HeapMatcher
from algorithms.optimal import OptimalMatcher
from models.driver import Driver
from models.passenger import Passenger
from models.trip import Trip
from utils.metrics import MetricsCollector
from utils.road_network import MICRO, RoadNetwork


ALGORITHM_REGISTRY: dict = {
    "greedy": GreedyMatcher,
    "heap": HeapMatcher,
    "dijkstra": DijkstraMatcher,
    "optimal": OptimalMatcher,
}


class Dispatcher:
    """
    Strategy-pattern dispatcher that delegates matching to a pluggable algorithm.

    The algorithm can be swapped at runtime without modifying any client code,
    fully demonstrating the Open/Closed Principle.

    If a road network is supplied, every trip is measured on it after matching,
    so all algorithms are judged by the same yardstick: the real street
    distance a driver has to cover, not what the algorithm *thought* it was.

    Usage:
        dispatcher = Dispatcher("heap", network=city)
        trips = dispatcher.dispatch(drivers, passengers)
        print(dispatcher.metrics)
    """

    def __init__(self, algorithm: str = "greedy", network: Optional[RoadNetwork] = None):
        self._algorithm_key = algorithm
        self._strategy: MatchingAlgorithm = self._resolve(algorithm)
        self._network = network
        self._metrics: Optional[MetricsCollector] = None
        self._last_trips: List[Trip] = []

    @staticmethod
    def _resolve(algorithm: str) -> MatchingAlgorithm:
        if algorithm not in ALGORITHM_REGISTRY:
            raise ValueError(
                f"Algorithm '{algorithm}' is not registered. "
                f"Available: {list(ALGORITHM_REGISTRY.keys())}"
            )
        return ALGORITHM_REGISTRY[algorithm]()

    def set_algorithm(self, algorithm: str):
        """Hot-swap the matching strategy at runtime."""
        self._algorithm_key = algorithm
        self._strategy = self._resolve(algorithm)

    @property
    def algorithm_name(self) -> str:
        return self._strategy.name

    @property
    def metrics(self) -> Optional[MetricsCollector]:
        return self._metrics

    @property
    def last_trips(self) -> List[Trip]:
        return self._last_trips

    def dispatch(
        self,
        drivers: List[Driver],
        passengers: List[Passenger],
    ) -> List[Trip]:
        """
        Run the selected algorithm against the given fleet and passengers.

        The timer covers only the matching itself (including any cost tables
        the algorithm builds), not the road measurement that follows.

        Returns:
            List of completed Trip objects.
        """
        metrics = MetricsCollector(
            algorithm_name=self._strategy.name,
            total_drivers=len(drivers),
            total_passengers=len(passengers),
        )

        metrics.start()
        trips = self._strategy.match(drivers, passengers, metrics, self._network)
        metrics.stop()

        if self._network is not None:
            self._measure_on_roads(trips, drivers, passengers, metrics)

        self._metrics = metrics
        self._last_trips = trips
        return trips

    def _measure_on_roads(
        self,
        trips: List[Trip],
        drivers: List[Driver],
        passengers: List[Passenger],
        metrics: MetricsCollector,
    ) -> None:
        """Replace each trip's distances with the true street distances."""
        net = self._network
        driver_by_id: Dict[str, Driver] = {d.id: d for d in drivers}
        passenger_by_id: Dict[str, Passenger] = {p.id: p for p in passengers}

        metrics.distances = []
        for trip in trips:
            d = driver_by_id[trip.driver_id]
            p = passenger_by_id[trip.passenger_id]
            d_pos = (d.latitude, d.longitude)
            p_pos = (p.pickup_lat, p.pickup_lon)
            drop_pos = (p.dropoff_lat, p.dropoff_lon)

            trip.pickup_distance = net.cost_micro_km(d_pos, p_pos) / MICRO
            trip.trip_distance = net.cost_micro_km(p_pos, drop_pos) / MICRO

            node_path = net.path(net.nearest_node(*d_pos), net.nearest_node(*p_pos))
            trip.pickup_path = [d_pos] + [net.nodes[n] for n in node_path] + [p_pos]
            metrics.distances.append(trip.pickup_distance)

    def algorithm_info(self) -> dict:
        return {
            "key": self._algorithm_key,
            "name": self._strategy.name,
            "time_complexity": self._strategy.time_complexity,
            "space_complexity": self._strategy.space_complexity,
        }

    @staticmethod
    def available_algorithms() -> List[dict]:
        return [
            {
                "key": key,
                "name": cls().name,
                "time_complexity": cls().time_complexity,
                "space_complexity": cls().space_complexity,
            }
            for key, cls in ALGORITHM_REGISTRY.items()
        ]
