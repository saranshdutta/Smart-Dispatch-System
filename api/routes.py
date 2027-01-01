from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from system.compare import compare_algorithms
from system.dispatcher import Dispatcher
from system.simulator import Simulator
from utils.config import SimulationConfig

router = APIRouter()


class SimulateRequest(BaseModel):
    num_drivers: int = Field(default=20, ge=1, le=500)
    num_passengers: int = Field(default=15, ge=1, le=500)
    algorithm: str = Field(default="greedy")
    lat_min: float = Field(default=28.58)
    lat_max: float = Field(default=28.68)
    lon_min: float = Field(default=77.15)
    lon_max: float = Field(default=77.27)
    seed: int = Field(default=42)
    demand: str = Field(default="uniform", description="'uniform' or 'hotspot'")


class CompareRequest(BaseModel):
    num_drivers: int = Field(default=40, ge=1, le=300)
    num_passengers: int = Field(default=30, ge=1, le=300)
    seed: int = Field(default=42)
    demand: str = Field(default="uniform", description="'uniform' or 'hotspot'")
    include_scenario: bool = Field(
        default=True, description="Include the road network, drivers and passengers"
    )


_last_result: dict = {}


@router.post("/simulate", tags=["Simulation"])
async def simulate(body: SimulateRequest):
    """
    Run a full ride-matching simulation with the specified algorithm and parameters.

    Returns matched trips, driver and passenger lists, and performance metrics.
    """
    global _last_result
    try:
        config = SimulationConfig(
            num_drivers=body.num_drivers,
            num_passengers=body.num_passengers,
            algorithm=body.algorithm,
            lat_min=body.lat_min,
            lat_max=body.lat_max,
            lon_min=body.lon_min,
            lon_max=body.lon_max,
            seed=body.seed,
            demand=body.demand,
        )
        config.validate()
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    simulator = Simulator(config)
    result = simulator.run()
    _last_result = result
    return result


@router.get("/drivers", tags=["Data"])
async def get_drivers():
    """Return the driver list from the most recent simulation."""
    if not _last_result:
        raise HTTPException(status_code=404, detail="No simulation has been run yet.")
    return {"drivers": _last_result.get("drivers", [])}


@router.get("/passengers", tags=["Data"])
async def get_passengers():
    """Return the passenger list from the most recent simulation."""
    if not _last_result:
        raise HTTPException(status_code=404, detail="No simulation has been run yet.")
    return {"passengers": _last_result.get("passengers", [])}


@router.get("/metrics", tags=["Analytics"])
async def get_metrics():
    """Return performance metrics from the most recent simulation."""
    if not _last_result:
        raise HTTPException(status_code=404, detail="No simulation has been run yet.")
    return {"metrics": _last_result.get("metrics", {})}


@router.get("/trips", tags=["Data"])
async def get_trips():
    """Return matched trips from the most recent simulation."""
    if not _last_result:
        raise HTTPException(status_code=404, detail="No simulation has been run yet.")
    return {"trips": _last_result.get("trips", [])}


@router.get("/algorithms", tags=["System"])
async def list_algorithms():
    """List all available matching algorithms with their complexity details."""
    return {"algorithms": Dispatcher.available_algorithms()}


@router.post("/compare", tags=["Analytics"])
async def compare(body: CompareRequest):
    """
    Race every algorithm on the same city, fleet and requests.

    Each trip is measured on the road network, so all algorithms are judged by
    real street distance. `optimality_gap_pct` shows how far each one is from
    the best total.
    """
    try:
        config = SimulationConfig(
            num_drivers=body.num_drivers,
            num_passengers=body.num_passengers,
            seed=body.seed,
            demand=body.demand,
        )
        config.validate()
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return compare_algorithms(config, include_scenario=body.include_scenario)


@router.post("/benchmark", tags=["Analytics"])
async def run_benchmark(
    num_drivers: int = Query(default=30, ge=5, le=200),
    num_passengers: int = Query(default=20, ge=5, le=200),
    seed: int = Query(default=99),
    demand: str = Query(default="uniform"),
):
    """
    Run all algorithms on identical input and return a side-by-side
    performance comparison (metrics only, no trip details).
    """
    try:
        config = SimulationConfig(
            num_drivers=num_drivers,
            num_passengers=num_passengers,
            seed=seed,
            demand=demand,
        )
        config.validate()
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    out = compare_algorithms(config, include_scenario=False)
    return {
        "benchmark": [out["results"][k]["metrics"] for k in out["ranking"]],
        "num_drivers": num_drivers,
        "num_passengers": num_passengers,
        "best": out["best"],
    }
