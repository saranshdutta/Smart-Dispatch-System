from dataclasses import dataclass


@dataclass
class SimulationConfig:
    """
    Configurable parameters for the ride-hailing simulation.

    These values control the size and geographic scope of the simulation
    and can be overridden via the API or CLI.
    """

    num_drivers: int = 20
    num_passengers: int = 15
    grid_size: float = 10.0
    # Default city: about 11 km x 12 km around central Delhi.
    lat_min: float = 28.58
    lat_max: float = 28.68
    lon_min: float = 77.15
    lon_max: float = 77.27
    algorithm: str = "greedy"
    seed: int = 42
    use_roads: bool = True       # measure real street distance on a road network
    grid_rows: int = 18          # intersections north-south
    grid_cols: int = 18          # intersections east-west
    demand: str = "uniform"      # "uniform" or "hotspot" (requests bunch up)

    VALID_ALGORITHMS = {"greedy", "heap", "dijkstra", "optimal"}
    VALID_DEMAND = {"uniform", "hotspot"}

    def validate(self):
        if self.algorithm not in self.VALID_ALGORITHMS:
            raise ValueError(
                f"Unknown algorithm '{self.algorithm}'. "
                f"Valid options: {self.VALID_ALGORITHMS}"
            )
        if self.num_drivers < 1 or self.num_passengers < 1:
            raise ValueError("Must have at least 1 driver and 1 passenger.")
        if self.lat_min >= self.lat_max or self.lon_min >= self.lon_max:
            raise ValueError("Invalid geographic bounds.")
        if self.demand not in self.VALID_DEMAND:
            raise ValueError(
                f"Unknown demand pattern '{self.demand}'. "
                f"Valid options: {self.VALID_DEMAND}"
            )
        if self.grid_rows < 2 or self.grid_cols < 2:
            raise ValueError("The road grid needs at least 2 rows and 2 columns.")

    def to_dict(self) -> dict:
        return {
            "num_drivers": self.num_drivers,
            "num_passengers": self.num_passengers,
            "algorithm": self.algorithm,
            "lat_range": [self.lat_min, self.lat_max],
            "lon_range": [self.lon_min, self.lon_max],
            "seed": self.seed,
            "demand": self.demand,
            "use_roads": self.use_roads,
            "grid": [self.grid_rows, self.grid_cols],
        }
