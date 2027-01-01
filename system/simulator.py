import random
from typing import Dict, List, Optional

from models.driver import Driver
from models.passenger import Passenger
from models.trip import Trip
from system.dispatcher import Dispatcher
from utils.config import SimulationConfig
from utils.metrics import MetricsCollector
from utils.road_network import RoadNetwork


class Simulator:
    """
    Orchestrates a full ride-matching simulation run.

    Builds a city road network, places drivers and passengers on it, then
    hands everything to the Dispatcher. Randomness is seeded, so the same
    config always produces the same city, fleet and requests.
    """

    def __init__(self, config: Optional[SimulationConfig] = None):
        self.config = config or SimulationConfig()
        self.config.validate()
        self._rng = random.Random(self.config.seed)
        self._network: Optional[RoadNetwork] = None
        self._drivers: List[Driver] = []
        self._passengers: List[Passenger] = []
        self._trips: List[Trip] = []
        self._metrics: Optional[MetricsCollector] = None

    # ── city ────────────────────────────────────────────────────────────────

    @property
    def network(self) -> Optional[RoadNetwork]:
        """The city's road network (None when use_roads is off)."""
        if self._network is None and self.config.use_roads:
            c = self.config
            self._network = RoadNetwork(
                rows=c.grid_rows,
                cols=c.grid_cols,
                bounds=(c.lat_min, c.lat_max, c.lon_min, c.lon_max),
                seed=c.seed,
            )
        return self._network

    # ── random placement ────────────────────────────────────────────────────

    def _random_lat(self) -> float:
        return self._rng.uniform(self.config.lat_min, self.config.lat_max)

    def _random_lon(self) -> float:
        return self._rng.uniform(self.config.lon_min, self.config.lon_max)

    def _random_place(self) -> tuple:
        """A uniformly random place: an intersection if roads are on."""
        net = self.network
        if net is not None:
            return net.nodes[self._rng.randrange(len(net.nodes))]
        return (self._random_lat(), self._random_lon())

    def _hotspot_centres(self, count: int = 2) -> List[tuple]:
        net = self.network
        return [
            (self._rng.randrange(net.rows), self._rng.randrange(net.cols))
            for _ in range(count)
        ]

    def _hotspot_place(self, centres: List[tuple]) -> tuple:
        """A place near one of the busy areas (roughly 1.5 blocks wide)."""
        net = self.network
        row, col = centres[self._rng.randrange(len(centres))]
        r = min(max(round(row + self._rng.gauss(0, 1.5)), 0), net.rows - 1)
        c = min(max(round(col + self._rng.gauss(0, 1.5)), 0), net.cols - 1)
        return net.nodes[net.node_id(r, c)]

    # ── population ──────────────────────────────────────────────────────────

    def generate_drivers(self) -> List[Driver]:
        """Generate a fleet of drivers at random locations."""
        drivers = []
        for i in range(self.config.num_drivers):
            lat, lon = self._random_place()
            drivers.append(
                Driver(
                    id=f"D{i + 1:03d}",
                    latitude=lat,
                    longitude=lon,
                    available=True,
                    rating=round(self._rng.uniform(3.5, 5.0), 2),
                )
            )
        self._drivers = drivers
        return drivers

    def generate_passengers(self) -> List[Passenger]:
        """Generate passengers with pickup and dropoff locations."""
        hotspots = (
            self._hotspot_centres()
            if self.config.demand == "hotspot" and self.network is not None
            else None
        )
        passengers = []
        for i in range(self.config.num_passengers):
            if hotspots:
                pickup = self._hotspot_place(hotspots)
            else:
                pickup = self._random_place()
            dropoff = self._random_place()
            passengers.append(
                Passenger(
                    id=f"P{i + 1:03d}",
                    pickup_lat=pickup[0],
                    pickup_lon=pickup[1],
                    dropoff_lat=dropoff[0],
                    dropoff_lon=dropoff[1],
                )
            )
        self._passengers = passengers
        return passengers

    def build_scenario(self) -> tuple:
        """Generate (and remember) the fleet and the requests."""
        _ = self.network
        return self.generate_drivers(), self.generate_passengers()

    # ── run ─────────────────────────────────────────────────────────────────

    def run(self) -> Dict:
        """
        Execute a complete simulation:
          1. Generate drivers and passengers
          2. Dispatch using the configured algorithm
          3. Collect and return metrics + trip data
        """
        drivers, passengers = self.build_scenario()

        dispatcher = Dispatcher(algorithm=self.config.algorithm, network=self.network)
        trips = dispatcher.dispatch(drivers, passengers)

        self._trips = trips
        self._metrics = dispatcher.metrics

        return {
            "algorithm": dispatcher.algorithm_info(),
            "trips": [t.to_dict() for t in trips],
            "metrics": self._metrics.to_dict() if self._metrics else {},
            "drivers": [d.to_dict() for d in drivers],
            "passengers": [p.to_dict() for p in passengers],
            "config": self.config.to_dict(),
        }

    @property
    def drivers(self) -> List[Driver]:
        return self._drivers

    @property
    def passengers(self) -> List[Passenger]:
        return self._passengers

    @property
    def trips(self) -> List[Trip]:
        return self._trips

    @property
    def metrics(self) -> Optional[MetricsCollector]:
        return self._metrics
