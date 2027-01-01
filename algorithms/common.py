"""Small helpers shared by the matching algorithms."""

from typing import List, Tuple

from models.driver import Driver
from models.passenger import Passenger
from models.trip import Trip
from utils.distance import haversine_distance

MICRO = 1_000_000


def build_trip(
    algorithm_name: str,
    driver: Driver,
    passenger: Passenger,
    pickup_km: float,
) -> Trip:
    """Create a Trip for one driver -> passenger match."""
    return Trip(
        driver_id=driver.id,
        passenger_id=passenger.id,
        pickup_distance=pickup_km,
        trip_distance=haversine_distance(
            passenger.pickup_lat,
            passenger.pickup_lon,
            passenger.dropoff_lat,
            passenger.dropoff_lon,
        ),
        route=[
            (driver.latitude, driver.longitude),
            (passenger.pickup_lat, passenger.pickup_lon),
            (passenger.dropoff_lat, passenger.dropoff_lon),
        ],
        algorithm_used=algorithm_name,
        status="completed",
    )


def points(items: List) -> List[Tuple[float, float]]:
    """(lat, lon) of drivers, or pickup points of passengers."""
    out = []
    for it in items:
        if isinstance(it, Driver):
            out.append((it.latitude, it.longitude))
        else:
            out.append((it.pickup_lat, it.pickup_lon))
    return out
