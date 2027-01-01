from abc import ABC, abstractmethod
from typing import List, Optional, Tuple

from models.driver import Driver
from models.passenger import Passenger
from models.trip import Trip
from utils.metrics import MetricsCollector
from utils.road_network import RoadNetwork


class MatchingAlgorithm(ABC):
    """
    Abstract Strategy base class for all matching algorithms.

    Implementing the Strategy Pattern allows the Dispatcher to swap
    algorithms at runtime without modifying client code.

    All subclasses must implement `match()` and expose `name` and
    `time_complexity` / `space_complexity` for benchmarking metadata.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @property
    @abstractmethod
    def time_complexity(self) -> str:
        ...

    @property
    @abstractmethod
    def space_complexity(self) -> str:
        ...

    @abstractmethod
    def match(
        self,
        drivers: List[Driver],
        passengers: List[Passenger],
        metrics: MetricsCollector,
        network: Optional[RoadNetwork] = None,
    ) -> List[Trip]:
        """
        Match available drivers to waiting passengers.

        Args:
            drivers: List of Driver objects (may include unavailable ones).
            passengers: List of Passenger objects waiting for a ride.
            metrics: MetricsCollector to record performance data.
            network: Road network. Road-aware algorithms use it; straight-line
                algorithms ignore it.

        Returns:
            List of Trip objects representing successful matches.
        """
        ...
