"""Application setup and HTTP routes."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request

from .config import Settings
from .models import Error, Price
from .providers import PROVIDERS
from .service import PriceService, PriceUnavailableError


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    async with httpx.AsyncClient() as client:
        app.state.price_service = PriceService(
            "BTC",
            client,
            PROVIDERS["BTC"],
            cache_ttl_seconds=settings.cache_ttl_seconds,
            request_timeout_seconds=settings.request_timeout_seconds,
        )
        yield


app = FastAPI(
    title="crypto-py-grid",
    description="The current price of Bitcoin in US dollars.",
    lifespan=lifespan,
)


@app.get("/api/v1/price", responses={503: {"model": Error}})
async def get_price(request: Request) -> Price:
    """Return the current price of one bitcoin in US dollars."""
    try:
        return await request.app.state.price_service.get_price()
    except PriceUnavailableError as error:
        raise HTTPException(503, "Bitcoin price is temporarily unavailable") from error


@app.get("/health")
async def health() -> dict[str, str]:
    """Report that the service is running, without calling any price source."""
    return {"status": "ok"}
