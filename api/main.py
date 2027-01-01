from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os

from api.routes import router

app = FastAPI(
    title="Smart Ride Matching & Dispatch System",
    description=(
        "A ride-hailing simulation backend that races four matching algorithms "
        "(Greedy, Heap, Dijkstra, Optimal) on one city road network."
    ),
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")


@app.get("/health", tags=["System"])
async def health_check():
    return {"status": "ok", "service": "Smart Dispatch API"}


# The dashboard is plain static files (the matching runs in the browser), so it
# is served from "/". This mount goes last so it never hides the API routes.
frontend_dir = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.isdir(frontend_dir):
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
