from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.api.v3.endpoints.legal import refresh_legal
from app.api.v3.endpoints.project import refresh_project
from app.api.v3.endpoints.spheres import warm_up as warm_up_spheres
from app.api.v3.router import api_router
from app.api.health import router as health_router
from app.utils.cors import cors_options
from app.utils.github_proxy import refresh_loop
from app.utils.logging_config import configure_logging
from app.version import VERSION
from fastapi.middleware.cors import CORSMiddleware
import asyncio
import os

# Before the API serves anything: loguru on its own logs from DEBUG up.
configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Load the spheres in the background: the API is up at once, and the first
    # sphere request does not wait for the providers
    warm_up_task = asyncio.create_task(warm_up_spheres())
    # Legal documents and project info come from GitHub through a cache that is refreshed
    # here, at start-up and then on a schedule, never by a visitor's request. Without a
    # cache there is nowhere to keep them, so nothing is fetched.
    tasks = [warm_up_task]
    if os.getenv("SWI_METSERVICES_CACHE_DISABLED", "false").lower() != "true":
        tasks.append(
            asyncio.create_task(refresh_loop([refresh_legal, refresh_project]))
        )
    yield
    for task in tasks:
        task.cancel()


app = FastAPI(title="SWI MetObs API", version=VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware, **cors_options(os.getenv("CORS_ALLOWED_ORIGINS", ""))
)

# Add health endpoints (not versioned)
app.include_router(health_router)

# Add versioned API endpoints
app.include_router(api_router, prefix="/v3")
